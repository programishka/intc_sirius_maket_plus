"""Чтение состояния OpenSpec changes — общее для queue_cli.py, stats.py и интерфейса очереди.

Чтение: метаданные и статусы, активные и архивные changes, зависимости и группы,
незакоммиченность, задачи, круги ревью и этап, разбор потока сессии исполнителя,
stats.json и расход. Запись — только строки status и priority в meta.yaml
(queue_cli.py set и клавиши интерфейса; интерфейс ещё и коммитит этот файл узким коммитом).
Пути — от корня репозитория, скрипты запускаются из него.
"""
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import yaml

CHANGES = Path("openspec/changes")
ARCHIVE = CHANGES / "archive"
LOGS = Path("logs")
AGENTS = Path(".claude/agents")
DATE_PREFIX_LEN = len("2026-10-24-")  # архивные папки: ГГГГ-ММ-ДД-<id>
STATUSES = {"draft", "ready", "in_progress", "failed", "postponed", "cancelled"}
# Поток сессии читается блоками, и после каждого рабочий поток уступает GIL: иначе, пока интерфейс
# разбирает поток в десятки мегабайт, его клавиши отвечали бы с задержкой в доли секунды
READ_BLOCK = 64 * 1024
YIELD_S = 0.001


# --- Changes, метаданные, зависимости и группы -----------------------------

def archived_ids() -> set[str]:
    """id сделанных changes — тех, что уже лежат в архиве."""
    if not ARCHIVE.exists():
        return set()
    return {p.name[DATE_PREFIX_LEN:] for p in ARCHIVE.iterdir() if p.is_dir()}


def read_meta(change_id: str, folder: Path = CHANGES) -> dict:
    f = folder / change_id / "meta.yaml"
    meta = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}) if f.exists() else {}
    meta.setdefault("status", "draft")
    meta.setdefault("priority", 100)
    meta.setdefault("depends_on", [])
    meta.setdefault("group", None)
    return meta


def archived_metas() -> dict[str, dict]:
    """Метаданные сделанных changes: по ним считаются уже сделанные части группы."""
    if not ARCHIVE.exists():
        return {}
    return {
        p.name[DATE_PREFIX_LEN:]: read_meta(p.name, ARCHIVE)
        for p in ARCHIVE.iterdir() if p.is_dir()
    }


def group_depth(metas: dict[str, dict], cid: str, seen: frozenset = frozenset()) -> int:
    """Номер части в группе: длина цепочки depends_on внутри группы до этой части."""
    m = metas[cid]
    inner = [d for d in m["depends_on"]
             if d in metas and metas[d]["group"] == m["group"] and d not in seen]
    return 1 + max((group_depth(metas, d, seen | {cid}) for d in inner), default=0)


def group_positions(metas: dict[str, dict]) -> dict[str, str]:
    """Место change в его группе — «lesson-dates 2/3» — по цепочке depends_on внутри группы."""
    totals: dict[str, int] = {}
    for m in metas.values():
        if m["group"]:
            totals[m["group"]] = totals.get(m["group"], 0) + 1
    return {cid: f"{m['group']} {group_depth(metas, cid)}/{totals[m['group']]}"
            for cid, m in metas.items() if m["group"]}


def active() -> list[tuple[str, dict]]:
    """Активные changes с их метаданными."""
    return [
        (d.name, read_meta(d.name))
        for d in sorted(CHANGES.iterdir())
        if d.is_dir() and d.name != "archive"
    ]


def blockers(meta: dict, done: set[str]) -> list[str]:
    """Зависимости, которые ещё не в архиве."""
    return [dep for dep in meta["depends_on"] if dep not in done]


def has_uncommitted(change_id: str) -> bool:
    """Change ещё дописывается: в его папке есть незакоммиченные правки
    (stats.json и errors/ в .gitignore и сюда не попадают)."""
    return bool(uncommitted_files(change_id))


def uncommitted_files(change_id: str) -> list[str]:
    """Незакоммиченные файлы папки change — пути от неё, каждый файл новой папки отдельно."""
    # -z: пути без кавычек и экранирования (кириллица, пробелы); у переименования следом идёт старый путь
    entries = iter(subprocess.run(
        ["git", "status", "--porcelain", "-z", "--untracked-files=all", "--", str(CHANGES / change_id)],
        capture_output=True, text=True, check=True,
    ).stdout.split("\0"))
    files = []
    for entry in entries:
        if entry:
            files.append(entry[3:].removeprefix(f"{CHANGES / change_id}/"))
            if "R" in entry[:2] or "C" in entry[:2]:   # переименование бывает и в индексе, и в рабочей копии
                next(entries, None)
    return files


# --- Статус и приоритет: правка meta.yaml и узкий коммит ---------------------

PRIORITY_STEP = 10   # шаг + и - в окне приоритета
ACTION_RU = {"ready": "в работу", "draft": "в черновик", "postponed": "отложен", "cancelled": "отменён"}
# Меню статуса: failed и in_progress ставит очередь, руками их не выбирают
STATUS_CHOICES = ["ready", "draft", "postponed", "cancelled"]


class ChangeRefused(Exception):
    """Смена статуса или приоритета не сделана; текст — причина для автора."""


def write_meta_field(change_id: str, key: str, value) -> None:
    """Заменить строку `<key>:` в meta.yaml, сохранив комментарий в ней и остальные строки файла.
    Нет файла — он создаётся с полями по умолчанию; нет строки — она добавляется в начало."""
    f = CHANGES / change_id / "meta.yaml"
    if not f.exists():
        f.write_text("status: draft\npriority: 100\ndepends_on: []\n", encoding="utf-8")
    lines = f.read_text(encoding="utf-8").splitlines()
    new = [f"{key}: {value}" + (l[l.index("#") - 1:] if "#" in l else "") if l.startswith(f"{key}:") else l
           for l in lines]
    if not any(l.startswith(f"{key}:") for l in lines):
        new.insert(0, f"{key}: {value}")
    f.write_text("\n".join(new) + "\n", encoding="utf-8")


def commit_status(change_id: str, status: str) -> str:
    """Статус из меню (STATUS_CHOICES) — в meta.yaml и сразу в git, только этот файл."""
    return commit_meta_field(change_id, "status", status, ACTION_RU[status])


def commit_priority(change_id: str, priority: int) -> str:
    """Приоритет из окна — число целиком (меньше — раньше), одним узким коммитом meta.yaml."""
    if not isinstance(priority, int) or isinstance(priority, bool) or priority < 0:
        raise ChangeRefused(f"{change_id}: приоритет — целое число от 0, а не {priority!r}")
    return commit_meta_field(change_id, "priority", priority, f"приоритет {priority}")


def commit_meta_field(change_id: str, key: str, value, action: str) -> str:
    """Проверить, что change можно менять, поменять поле и закоммитить только meta.yaml.
    Коммит не удался — файл возвращается к прежнему виду, а текст git становится причиной отказа."""
    ensure_changeable(change_id)
    if read_meta(change_id)[key] == value:   # пустой коммит git не примет, а сообщение его было бы непонятным
        raise ChangeRefused(f"{change_id}: {key} уже {value} — менять нечего")
    meta_file = CHANGES / change_id / "meta.yaml"
    before = meta_file.read_text(encoding="utf-8")
    write_meta_field(change_id, key, value)
    message = commit_message(change_id, action)
    # --only коммитит только этот путь: то, что автор уже положил в индекс, остаётся в индексе
    done = subprocess.run(["git", "commit", "--only", "-q", "-m", message, "--", str(meta_file)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        meta_file.write_text(before, encoding="utf-8")
        raise ChangeRefused(f"git не принял коммит, {change_id} не изменён: "
                            + (done.stderr.strip() or done.stdout.strip() or f"код {done.returncode}"))
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    return f"{commit} {message}"


def commit_message(change_id: str, action: str) -> str:
    return f"chore({read_meta(change_id)['group'] or 'openspec'}): {change_id} — {action}"


def ensure_changeable(change_id: str) -> None:
    """Менять можно только активный change не в работе, у которого закоммичено всё, кроме, может быть, meta.yaml:
    его правку (например, failed от очереди) узкий коммит заберёт вместе со своей."""
    if not (CHANGES / change_id / "meta.yaml").exists():
        raise ChangeRefused(f"{change_id}: нет meta.yaml — создайте и закоммитьте его")
    if read_meta(change_id)["status"] == "in_progress":
        raise ChangeRefused(f"{change_id} в работе у очереди — сначала остановите очередь")
    if blocking := files_blocking_commit(change_id):
        raise ChangeRefused(f"{change_id}: незакоммичены {', '.join(blocking)} — сначала закоммитьте их")


def files_blocking_commit(change_id: str) -> list[str]:
    return [f for f in uncommitted_files(change_id) if f != "meta.yaml"]


def status_preview(change_id: str) -> dict:
    """Что меню статуса показывает до коммита: текущий статус, варианты с текстом коммита,
    файлы, из-за которых коммит невозможен, и незакоммиченная правка meta.yaml, которая войдёт в коммит."""
    status = read_meta(change_id)["status"]
    diff = subprocess.run(["git", "diff", "HEAD", "--", str(CHANGES / change_id / "meta.yaml")],
                          capture_output=True, text=True, check=True).stdout
    return {
        "status": status,
        "choices": [(s, commit_message(change_id, ACTION_RU[s])) for s in STATUS_CHOICES if s != status],
        "blocking": files_blocking_commit(change_id),
        "meta_diff": [line for line in diff.splitlines() if line[:1] in "+-" and line[:3] not in ("+++", "---")],
    }


# Порядок changes в списках. Незакоммиченный draft автор пишет прямо сейчас —
# он скоро станет ready, поэтому выше обычных черновиков.
LIST_ORDER = ["in_progress", "failed", "ready", "draft_writing", "draft", "postponed", "cancelled"]


def list_status(change_id: str, meta: dict) -> str:
    """Статус для списков: как в meta.yaml, но черновик, который пишется, — draft_writing."""
    return "draft_writing" if meta["status"] == "draft" and has_uncommitted(change_id) else meta["status"]


def ordered_active() -> list[tuple[str, dict]]:
    """Активные changes в порядке списков: по статусу (LIST_ORDER), затем по приоритету и имени."""
    def rank(item: tuple[str, dict]) -> tuple[int, int, str]:
        cid, m = item
        status = list_status(cid, m)
        return (LIST_ORDER.index(status) if status in LIST_ORDER else len(LIST_ORDER), m["priority"], cid)

    return sorted(active(), key=rank)


def next_ready() -> str | None:
    """Следующий change, который возьмёт очередь: ready, зависимости в архиве, всё закоммичено."""
    done = archived_ids()
    ready = [
        (m["priority"], cid)
        for cid, m in active()
        if m["status"] == "ready" and not blockers(m, done) and not has_uncommitted(cid)
    ]
    return min(ready)[1] if ready else None


def queue_pid() -> int | None:
    """PID фоновой очереди, если она работает (logs/.queue.lock/pid и живой процесс)."""
    f = LOGS / ".queue.lock" / "pid"
    try:
        pid = int(f.read_text(encoding="utf-8").strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return None
    return pid


def archived_folders() -> list[Path]:
    """Папки сделанных changes, новые сверху (имя папки начинается с даты архивации)."""
    if not ARCHIVE.exists():
        return []
    return sorted((p for p in ARCHIVE.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)


def relations(change_id: str) -> dict:
    """Связи change: от чего зависит и в каком они состоянии, кто зависит от него, его группа по порядку.
    Состояние — «archived», статус из meta.yaml или «missing», если такого change нет."""
    done, current = archived_metas(), dict(active())
    metas = {**done, **current}
    meta = metas.get(change_id) or read_meta(change_id)

    def state_of(cid: str) -> str:
        return "archived" if cid in done else current[cid]["status"] if cid in current else "missing"

    parts = sorted((cid for cid, m in metas.items() if meta["group"] and m["group"] == meta["group"]),
                   key=lambda cid: (group_depth(metas, cid), cid))
    return {
        "depends": [(dep, state_of(dep)) for dep in meta["depends_on"]],
        "dependents": [(cid, state_of(cid)) for cid, m in sorted(metas.items()) if change_id in m["depends_on"]],
        "group": meta["group"],
        "parts": [(cid, state_of(cid)) for cid in parts],
        "cancelled": [dep for dep in meta["depends_on"] if state_of(dep) == "cancelled"],
    }


# --- Разбор потока одной сессии --------------------------------------------

def total_tokens(usage: dict) -> int:
    return sum(usage.get(k, 0) for k in (
        "input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def subagent_effort(agent_type: str) -> str | None:
    f = AGENTS / f"{agent_type}.md"
    if not f.exists():
        return None
    m = re.search(r"^effort:\s*(\S+)", f.read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else None


def short_path(path: str) -> str:
    """Путь от корня репозитория: в карточке важен файл, а не домашняя папка."""
    root = str(Path.cwd()) + "/"
    return path[len(root):] if path.startswith(root) else path


def describe_action(name: str | None, args: dict) -> str:
    """Что делает вызов исполнителя — для строки «Сейчас» в карточке."""
    path = short_path(str(args.get("file_path", "")))
    match name:
        case "Edit" | "MultiEdit" | "NotebookEdit":
            return f"правит {path}"
        case "Write":
            return f"пишет {path}"
        case "Read":
            return f"читает {path}"
        case "Grep" | "Glob":
            return f"ищет {args.get('pattern', '')}"
        case "Bash":
            return f"запускает: {args.get('description') or str(args.get('command', ''))[:80]}"
        case "Skill":
            return f"skill {args.get('skill', '')}"
        case "Agent":
            return f"запускает субагента {args.get('subagent_type', '')}"
    return name or ""


def is_change_action(name: str | None, args: dict) -> bool:
    """Вызов, который что-то меняет: правка файла, коммит, skill. До первого такого — чтение контекста."""
    return name in ("Edit", "Write", "MultiEdit", "NotebookEdit", "Skill") or (
        name == "Bash" and "git commit" in str(args.get("command", "")))


class SessionTally:
    """Расход одной сессии, который дочитывает поток с последней позиции: на потоке в десятки
    мегабайт каждое обновление разбирает только новые строки. Итог тот же, что у разбора целиком."""

    def __init__(self, stream: Path):
        self.stream = stream
        self.offset = 0                         # байт потока, до которого всё разобрано
        self.inode = None                       # другой inode — поток записали заново, считать с начала
        self.executor: dict[str, int] = {}      # message.id → токены (событий на сообщение бывает несколько)
        self.cache_read: dict[str, int] = {}    # message.id → из них повторное чтение кэша
        self.subagents: dict[str, dict] = {}    # task_id → сведения о субагенте
        self.background: dict[str, dict] = {}   # task_id фоновой команды → что делает, идёт ли, с какого момента
        self.result = None
        self.model = None
        self.last_seen = None                   # время последнего события с отметкой — начало следующей команды
        self.pending: dict[str, dict] = {}      # tool_use_id → вызов исполнителя, результата которого ещё нет
        self.acted = False                      # исполнитель уже что-то менял — чтение контекста позади
        self.last_action = ""                   # последний вызов исполнителя человеческими словами

    def catch_up(self) -> "SessionTally":
        """Дочитать новые строки. Недописанная последняя строка (сессия ещё идёт) ждёт следующего раза."""
        info = self.stream.stat()
        if info.st_ino != self.inode or info.st_size < self.offset:
            self.__init__(self.stream)
            self.inode = info.st_ino
        read, tail = 0, b""
        with open(self.stream, "rb") as f:
            f.seek(self.offset)
            while block := f.read(READ_BLOCK):
                read += len(block)
                *lines, tail = (tail + block).split(b"\n")
                for line in lines:
                    if (event := parse_event(line)) is not None:
                        self.add(event)
                time.sleep(YIELD_S)
        if tail.strip() and (event := parse_event(tail)) is not None:   # законченный поток без перевода строки
            self.add(event)
            tail = b""
        self.offset += read - len(tail)
        return self

    def add(self, e: dict) -> None:
        kind, sub = e.get("type"), e.get("subtype")
        self.last_seen = e.get("timestamp") or self.last_seen
        if sub == "init":
            self.model = e.get("model")
        elif kind == "assistant" and e.get("parent_tool_use_id") is None:
            self.add_executor_message(e.get("message") or {})
        elif kind == "user" and e.get("parent_tool_use_id") is None and isinstance((e.get("message") or {}).get("content"), list):
            for c in e["message"]["content"]:
                if c.get("type") == "tool_result":
                    self.pending.pop(c.get("tool_use_id"), None)
        elif sub == "task_started" and e.get("task_type") == "local_bash":
            self.background[e["task_id"]] = {"description": e.get("description") or "команда",
                                             "since": self.last_seen, "running": True}
        elif sub == "task_notification" and e.get("task_id") in self.background:
            self.background[e["task_id"]]["running"] = False
        elif sub == "task_started":
            self.subagents[e["task_id"]] = {"type": e.get("subagent_type"), "running": True}
        elif sub == "task_notification" and e.get("task_id") in self.subagents:
            usage = e.get("usage") or {}
            self.subagents[e["task_id"]].update(
                running=False, tokens=usage.get("total_tokens", 0),
                tool_uses=usage.get("tool_uses", 0), duration_s=round(usage.get("duration_ms", 0) / 1000),
                status=e.get("status"))
        if kind == "user" and isinstance(e.get("tool_use_result"), dict):
            r = e["tool_use_result"]
            if r.get("agentId") in self.subagents:
                self.subagents[r["agentId"]]["model"] = r.get("resolvedModel")
        elif kind == "result":
            self.result = e

    def add_executor_message(self, msg: dict) -> None:
        key, usage = msg.get("id", len(self.executor)), msg.get("usage") or {}
        self.executor[key] = total_tokens(usage)
        self.cache_read[key] = usage.get("cache_read_input_tokens", 0)
        for c in msg.get("content") or []:
            if c.get("type") == "tool_use":
                self.pending[c["id"]] = {"name": c.get("name"), "input": c.get("input") or {}}
                self.last_action = describe_action(c.get("name"), c.get("input") or {})
                self.acted |= is_change_action(c.get("name"), c.get("input") or {})

    def summary(self) -> dict:
        subagents = [{**s, "effort": subagent_effort(s["type"] or "")} for s in self.subagents.values()]
        return {"model": self.model, "executor_tokens": sum(self.executor.values()),
                "executor_cache_read": sum(self.cache_read.values()),
                "subagents": subagents, "background": len(self.background),
                "background_running": [b for b in self.background.values() if b["running"]], "result": self.result,
                "pending": list(self.pending.values()), "acted": self.acted, "last_action": self.last_action}


def parse_event(line: bytes) -> dict | None:
    try:
        return json.loads(line.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return None


def summarize_session(stream: Path) -> dict:
    """Расход сессии разом: исполнитель отдельно, каждый субагент отдельно, итог — если сессия кончилась."""
    return SessionTally(stream).catch_up().summary()


_tallies: dict[Path, SessionTally] = {}   # поток → его накопитель: spending() на каждом обновлении дочитывает
_tallies_lock = threading.Lock()          # интерфейс читает в рабочем потоке, а дочитывать один поток дважды нельзя


def tally_of(stream: Path) -> dict:
    """Расход сессии по накопителю этого потока: разбирается только дописанное с прошлого раза."""
    with _tallies_lock:
        for gone in [path for path in _tallies if not path.exists()]:   # потоки удалённых сессий не держим в памяти
            del _tallies[gone]
        return _tallies.setdefault(stream.resolve(), SessionTally(stream)).catch_up().summary()


# --- stats.json change -----------------------------------------------------

def change_dir(change_id: str) -> Path:
    folder = CHANGES / change_id
    if folder.exists():
        return folder
    # Точное совпадение id: по одному концу имени tui-state нашёлся бы и openspec-tui-state
    archived = [p for p in sorted(ARCHIVE.glob(f"*-{change_id}")) if p.name[DATE_PREFIX_LEN:] == change_id]
    return archived[-1] if archived else folder


def load_stats(change_id: str) -> dict:
    f = change_dir(change_id) / "stats.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"change": change_id, "sessions": []}


# --- Отчёты о неудачах (errors/ change) ------------------------------------

def error_reports(change_id: str) -> list[dict]:
    """Отчёты очереди о неудачах change, новые сверху (имя файла — дата и время неудачи)."""
    return [read_error_report(f) for f in sorted((change_dir(change_id) / "errors").glob("*.log"), reverse=True)]


def read_error_report(path: Path) -> dict:
    """Отчёт run-queue.sh: время, причина, неотмеченные задачи, первый и последний абзац ответа исполнителя."""
    text = path.read_text(encoding="utf-8", errors="replace")
    field = lambda name: (re.search(rf"^{name}:\s*(.+)$", text, re.M) or [None, "—"])[1]
    tasks_block = text.split("Неотмеченные задачи:", 1)[-1].split("\n\n", 1)[0]
    answer = text.split("последний ответ каждой:", 1)[-1]
    answer_lines = [l.strip() for l in answer.splitlines()
                    if l.strip() and not l.startswith("=== model=")]
    return {
        "path": path, "time": field("Время"), "reason": field("Причина"),
        "tasks": [l.strip()[6:] for l in tasks_block.splitlines() if l.strip().startswith("- [ ]")],
        "summary": answer_lines[0] if answer_lines else "",
        "next_step": answer_lines[-1] if len(answer_lines) > 1 else "",
        "text": text,
    }


# --- Задачи, круги ревью и этап --------------------------------------------

def review_rounds(folder: Path) -> int:
    f = folder / "review.md"
    return len(re.findall(r"^## Круг \d+", f.read_text(encoding="utf-8"), re.M)) if f.exists() else 0


def task_counts(folder: Path) -> tuple[int, int]:
    f = folder / "tasks.md"
    if not f.exists():
        return 0, 0
    marks = re.findall(r"^\s*- \[(.?)\]", f.read_text(encoding="utf-8"), re.M)
    return sum(m.strip().lower() == "x" for m in marks), len(marks)


QUEUE_STAGES = ["Проверки проекта", "Архивация", "Коммит архива", "Готово"]


def task_groups(folder: Path) -> list[tuple[str, list[tuple[bool, str]]]]:
    """Группы задач tasks.md по порядку: заголовок и задачи (отмечена ли, текст)."""
    f = folder / "tasks.md"
    groups: list[tuple[str, list[tuple[bool, str]]]] = []
    for line in (f.read_text(encoding="utf-8").splitlines() if f.exists() else []):
        if line.startswith("## "):
            groups.append((line[3:].strip(), []))
        elif (m := re.match(r"^\s*- \[(.?)\]\s*(.*)", line)) and groups:
            groups[-1][1].append((m.group(1).strip().lower() == "x", m.group(2)))
    return groups


def is_sync_task(text: str) -> bool:
    return "sync" in text.lower() or "синхрониз" in text.lower()


def task_stages(folder: Path) -> list[str]:
    """Оставшиеся этапы по tasks.md: группы с неотмеченными задачами, ревью с номером круга,
    задача sync — отдельным этапом «Синхронизация specs»."""
    stages = []
    for heading, tasks in task_groups(folder):
        open_tasks = [t for done, t in tasks if not done]
        work = [t for t in open_tasks if not is_sync_task(t)]
        if work:
            stages.append(f"Ревью: круг {review_rounds(folder) + 1}" if "ревью" in heading.lower() else heading)
        if len(work) < len(open_tasks):
            stages.append("Синхронизация specs")
    return stages


def stage_now(change_id: str, folder: Path, sp: dict) -> tuple[str, str]:
    """Текущий и следующий этап change. Шаги очереди — из logs/<change>.stage, шаги исполнителя —
    из ожидающего вызова в потоке и tasks.md."""
    f = LOGS / f"{change_id}.stage"
    marker = f.read_text(encoding="utf-8").strip() if f.exists() else "Исполнитель"
    if marker in QUEUE_STAGES:
        return marker, QUEUE_STAGES[QUEUE_STAGES.index(marker) + 1]
    remaining = task_stages(folder) + ["Отчёт исполнителя", "Проверки проекта"]
    if marker == "Активация":
        return "Активация", "Чтение контекста"
    if sp["session_running"] and not sp["acted"]:
        return "Чтение контекста", remaining[0]
    for call in sp["pending"]:
        if call["name"] == "Bash" and "git commit" in str(call["input"].get("command", "")):
            return "Коммит", remaining[0]
        if call["name"] == "Skill" and "sync" in str(call["input"]):
            return "Синхронизация specs", remaining[1] if remaining[0] == "Синхронизация specs" else remaining[0]
    return remaining[0], remaining[1]


# --- Расход по сессиям change ----------------------------------------------

def sessions_of(change_id: str) -> list[Path]:
    return sorted(LOGS.glob(f"{change_id}.*.jsonl"), key=lambda p: p.stat().st_mtime)


def spending(change_id: str) -> dict:
    """Расход на лету по потокам сессий, включая идущую; каждый поток дочитывается с прошлой позиции."""
    total = {"executor": 0, "cache_read": 0, "subagents": 0, "cost": 0.0, "background": 0,
             "sessions": 0, "effort": "", "model": "", "running": [], "finished": 0, "background_running": [],
             "session_running": False, "pending": [], "acted": False, "last_action": "", "streams": []}
    for stream in sessions_of(change_id):
        s = tally_of(stream)
        effort = stream.name.rsplit("-", 1)[-1].removesuffix(".jsonl")
        total["streams"].append({"model": s["model"], "effort": effort, "running": s["result"] is None})
        total["executor"] += s["executor_tokens"]
        total["cache_read"] += s["executor_cache_read"]
        total["sessions"] += 1
        total["background"] += s["background"]
        total["background_running"] += s["background_running"]
        total["model"] = s["model"] or total["model"]
        total["effort"] = effort
        for a in s["subagents"]:
            total["subagents"] += a.get("tokens", 0)
            if a.get("running"):
                total["running"].append(a)
            else:
                total["finished"] += 1
        if s["result"]:
            total["cost"] += s["result"].get("total_cost_usd", 0)
        total["session_running"] = s["result"] is None   # итог есть только у законченной сессии
        total["pending"], total["acted"], total["last_action"] = s["pending"], s["acted"], s["last_action"]
    return total


def elapsed(change_id: str) -> str:
    """Сколько change в работе — от отметки очереди logs/<change>.started."""
    f = LOGS / f"{change_id}.started"
    if not f.exists():
        return ""
    try:
        minutes = int((time.time() - float(f.read_text())) // 60)
    except ValueError:   # очередь как раз переписывает отметку: файл пуст
        return ""
    return f"{minutes // 60} ч {minutes % 60:02d} мин" if minutes >= 60 else f"{minutes} мин"


# --- Расход по stats.json ----------------------------------------------------

def human(n: float) -> str:
    """Токены коротко: миллионы — с тремя знаками после запятой (1.412M), тысячи — с одним (968.8k)."""
    if n >= 1e6:
        return f"{n / 1e6:.3f}M"
    if n >= 1e3:
        return f"{n / 1e3:.1f}k"
    return str(int(n))


def change_spending(change_id: str) -> dict:
    """Записанные сессии change из stats.json, у каждой — токены субагентов; итог change и суммы."""
    stats = load_stats(change_id)
    sessions = [{**s, "subagent_tokens": sum(a.get("tokens", 0) for a in s["subagents"])}
                for s in stats.get("sessions", [])]
    return {
        "sessions": sessions,
        "outcome": stats.get("outcome", "идёт"),
        "executor": sum(s["executor_tokens"] for s in sessions),
        "subagents": sum(s["subagent_tokens"] for s in sessions),
        "cost": sum(s["cost_usd"] for s in sessions),
        "duration_s": sum(s["duration_s"] for s in sessions),
    }


def report_lines() -> list[str]:
    """Расход по всем changes со stats.json, как печатает make openspec_stats: строка на change, итог и средние."""
    files = sorted(ARCHIVE.glob("*/stats.json")) + sorted(CHANGES.glob("*/stats.json"))
    if not files:
        return ["Нет stats.json ни у одного change — статистика копится с первого прогона очереди"]
    lines = [f"{'change':<30} {'итог':<9} {'задачи':>7} {'ревью':>5} {'сессии':<14} "
             f"{'исполн.':>8} {'субаг.':>8} {'время':>7} {'$':>7}"]
    sums = {"exec": 0, "sub": 0, "cost": 0.0, "dur": 0, "n": 0}
    for f in files:
        st = json.loads(f.read_text(encoding="utf-8"))
        ss = st.get("sessions", [])
        execu = sum(s["executor_tokens"] for s in ss)
        sub = sum(a.get("tokens", 0) for s in ss for a in s["subagents"])
        cost = sum(s["cost_usd"] for s in ss)
        dur = sum(s["duration_s"] for s in ss)
        efforts = "→".join(s["effort"] for s in ss) or "—"
        lines.append(f"{st['change'][:30]:<30} {st.get('outcome', 'идёт'):<9} {st.get('tasks', '—'):>7} "
                     f"{st.get('review_rounds', '—'):>5} {efforts:<14} {human(execu):>8} {human(sub):>8} "
                     f"{dur // 60:>5} м {cost:>7.2f}")
        for k, v in (("exec", execu), ("sub", sub), ("cost", cost), ("dur", dur), ("n", 1)):
            sums[k] += v
    n = sums["n"]
    share = 100 * sums["sub"] / (sums["exec"] + sums["sub"]) if sums["exec"] + sums["sub"] else 0
    lines += ["", f"Всего {n}: исполнитель {human(sums['exec'])}, субагенты {human(sums['sub'])} "
                  f"({share:.0f}% токенов), {sums['dur'] // 60} мин, ${sums['cost']:.2f}; "
                  f"в среднем на change ${sums['cost'] / n:.2f} и {sums['dur'] // 60 // n} мин"]
    return lines


# --- Лог очереди -------------------------------------------------------------

class LogTail:
    """Хвост лога, который дописывается и ротируется (rotate_log.py переименовывает его в .1 и начинает новый).
    Первое чтение — последние строки файла, дальше — только дописанные; сменился inode или файл стал короче —
    это новый файл, он читается с начала."""

    def __init__(self, path: Path, first_lines: int = 500):
        self.path = path
        self.first_lines = first_lines
        self.inode = None
        self.offset = 0
        self.rest = b""                         # недописанная последняя строка ждёт перевода строки

    def new_lines(self) -> list[str]:
        try:
            info = self.path.stat()
        except FileNotFoundError:
            return []
        first = self.inode is None
        chunk = b""
        if info.st_ino != self.inode or info.st_size < self.offset:
            chunk = self.rest_of_rotated()
            self.inode, self.offset = info.st_ino, 0
        with open(self.path, "rb") as f:
            f.seek(self.offset)
            fresh = f.read()
        self.offset += len(fresh)
        *lines, self.rest = (self.rest + chunk + fresh).split(b"\n")
        text = [line.decode("utf-8", errors="replace") for line in lines]
        return text[-self.first_lines:] if first else text

    def rest_of_rotated(self) -> bytes:
        """Конец прежнего файла, дописанный до ротации: он теперь <лог>.1."""
        rotated = self.path.with_name(self.path.name + ".1")
        try:
            if rotated.stat().st_ino != self.inode:
                return b""
            with open(rotated, "rb") as f:
                f.seek(self.offset)
                return f.read()
        except FileNotFoundError:
            return b""
