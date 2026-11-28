#!/usr/bin/env python3
"""Интерфейс очереди OpenSpec в терминале, в духе lazydocker: слева выбираешь change, справа смотришь.

Запуск из корня репозитория: make openspec_tui (или ./venv/bin/python openspec/queue_mode/tui.py).
Нужен Textual: ./venv/bin/pip install -r openspec/queue_mode/requirements.txt

Слева — панели «Очередь», «Changes», «Архив», справа — вкладки документов выбранного change,
его прогресса, ошибок, связей и расхода, а также лог очереди. Состояние перечитывается раз в 2 с:
потоки сессий и лог — в рабочем потоке, чтобы клавиши не ждали диска.

Просмотр ничего не пишет в репозиторий. Пишут только клавиши действий: статус и приоритет
выбранного change (узкий коммит его meta.yaml), запуск и остановка фоновой очереди (цели make),
ответы на запросы подтверждения исполнителя и режим автоподтверждения (approvals.py).
Действие с последствиями сначала открывает окно: меню статуса с текстом коммита, режим
подтверждений перед запуском очереди, запрос исполнителя целиком.
Итог действия и причина отказа — в строке состояния над подсказкой клавиш.
Подсказка показывает только применимые сейчас клавиши; все клавиши — в окне помощи по «?».
"""
import inspect
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# Без __pycache__: иначе он появляется в рабочем дереве.
sys.dont_write_bytecode = True

try:
    import textual  # noqa: F401
except ImportError:
    sys.exit("Для интерфейса очереди нужен Textual. Установите: ./venv/bin/pip install -r openspec/queue_mode/requirements.txt")

import yaml  # noqa: E402
from rich.cells import cell_len  # noqa: E402
from textual import work  # noqa: E402
from textual.app import App, ComposeResult, SuspendNotSupported  # noqa: E402
from textual.binding import Binding  # noqa: E402
from textual.containers import Horizontal, Vertical, VerticalScroll  # noqa: E402
from textual.content import Content  # noqa: E402
from textual.markup import escape  # noqa: E402
from textual.message import Message  # noqa: E402
from textual.screen import ModalScreen  # noqa: E402
from textual.widget import Widget  # noqa: E402
from textual.widgets import (  # noqa: E402
    Button, Input, Label, ListItem, ListView, Log, Markdown, OptionList, ProgressBar, Static, TabbedContent, TabPane,
)
from textual.widgets.option_list import Option  # noqa: E402

import approvals  # noqa: E402
from approvals_mcp import is_dangerous  # noqa: E402
from openspec_state import (  # noqa: E402
    ARCHIVE, CHANGES, DATE_PREFIX_LEN, LOGS, PRIORITY_STEP, ChangeRefused, LogTail, archived_folders, archived_metas,
    change_dir, change_spending, commit_message, commit_priority, commit_status, elapsed, error_reports, group_positions,
    human,
    list_status, next_ready, ordered_active, queue_pid, read_meta, relations, report_lines, review_rounds, spending,
    stage_now, status_preview, task_counts,
)

REFRESH_S = 2
PRIORITY_SCALE = 200   # шкала приоритета 0…200 (в проекте сейчас 80 и 100); число больше расширяет её
ROW_WIDTH = 38      # строка панели слева: длинные имена обрезаются, а не переносятся
NO_FILE = "нет файла"
DOC_TABS = {"proposal": "Proposal", "design": "Design", "tasks": "Tasks", "specs": "Specs"}
STATE_TABS = {"progress": "Прогресс", "errors": "Ошибки", "relations": "Связи", "spending": "Расход", "log": "Лог очереди"}
TABS = {**DOC_TABS, **STATE_TABS}
DOC_FILES = {"proposal": "proposal.md", "design": "design.md", "tasks": "tasks.md"}
STATUS_RU = {"in_progress": "в работе", "failed": "не получился", "ready": "ready", "draft_writing": "draft, пишется",
             "draft": "draft", "postponed": "отложен", "cancelled": "отменён"}
# Состояние change в связях: зависимость в архиве или в работе, остальные — ждут своей очереди
RELATION_RU = {"archived": "в архиве", "in_progress": "в работе", "cancelled": "отменён", "missing": "нет такого change"}
NO_ERRORS = "ошибок нет"
HINT_GAP = 2        # пробелы между подсказками клавиш внизу
# Окно помощи: все клавиши, в том числе те, что подсказка внизу не показывает
HELP = {
    "Навигация": [("↑ ↓  j k", "выше и ниже в списке или документе"), ("pgup pgdn", "страница выше и ниже"),
                  ("end", "в конец лога очереди"), ("tab", "следующая панель (shift+tab — предыдущая)")],
    "Вкладки": [(str(n), title) for n, title in enumerate(TABS.values(), 1)],
    "Панели": [("c", "Changes"), ("a", "Архив"), ("d", "в документ открытой вкладки")],
    "Change": [("x", "меню статуса: в работу, в черновик, отложить, отменить — с текстом коммита"),
               ("p", "приоритет: число или шкала, одним коммитом"), ("l", "лог change в редакторе"), ("e", "последний отчёт об ошибке")],
    "Очередь": [("s", "запустить фоновую очередь — сначала спросит режим подтверждений"), ("S", "остановить её")],
    "Подтверждения": [("w", "к запросам"), ("⏎", "запрос целиком (двойной щелчок — то же)"),
                      ("y", "разрешить запрос"), ("n", "отклонить запрос"),
                      ("u", "автоподтверждение: включить или выключить"), ("h", "история решений")],
    "Прочее": [("^p", "палитра команд: поиск команды по названию, смена темы"), ("?", "эта помощь"),
               ("esc", "закрыть помощь или окно"), ("q", "выход"),
               ("мышь", "щелчок выбирает, колесо прокручивает, подсказки внизу нажимаются")],
    "В окнах": [("r d p c", "меню статуса: в работу, в черновик, отложить, отменить"),
                ("a m", "запуск очереди: всё автоматически, вручную"),
                ("← → home end", "окно приоритета: шкала на 1 и к краям; цифры — ввести число"),
                ("+ - pgup pgdn", "окно приоритета: на 10 (+ — выше, то есть число меньше)"),
                ("y n a", "запрос: разрешить, отклонить, разрешать всё автоматически")],
}
# Меню статуса: клавиша и что сделать; failed и in_progress ставит очередь
STATUS_MENU = {"ready": ("r", "в работу"), "draft": ("d", "в черновик"), "postponed": ("p", "отложить"),
               "cancelled": ("c", "отменить")}
# Файл, который автор или очередь сохраняют прямо сейчас, бывает недописан: такой цикл обновления пропускается
READ_ERRORS = (OSError, UnicodeDecodeError, yaml.YAMLError, subprocess.CalledProcessError, ValueError)


def tab_title(tab: str) -> str:
    """Название вкладки с её номером: цифра на вкладке — та же клавиша, что её открывает."""
    return f"[b $text-warning]{list(TABS).index(tab) + 1}[/] {TABS[tab]}"


def fit(text: str, width: int = ROW_WIDTH) -> str:
    return text[:width - 1] + "…" if len(text) > width else text


def percent_done(folder: Path) -> str:
    done, total = task_counts(folder)
    return f"{100 * done // total}%" if total else "—"


def document(change_id: str | None, folder: Path, tab: str) -> tuple[tuple, str]:
    """Текст вкладки и его подпись (change, файлы и время изменения): по подписи видно, что файл менялся."""
    if change_id is None:
        return (None,), NO_FILE
    files = sorted(folder.glob("specs/*/spec.md")) if tab == "specs" else [folder / DOC_FILES[tab]]
    try:
        signature = tuple((f, f.stat().st_mtime_ns) for f in files if f.exists())
        parts = [(f"`{f.relative_to(folder)}`\n\n" if tab == "specs" else "") + f.read_text(encoding="utf-8")
                 for f, _ in signature]
    except FileNotFoundError:   # change архивируют прямо сейчас: папка переехала, следующее обновление найдёт её
        return (change_id,), NO_FILE
    except UnicodeDecodeError:
        return (change_id, *signature), "файл не читается: в нём не UTF-8"
    return (change_id, *signature), "\n\n".join(parts) if parts else NO_FILE


# --- Вкладки состояния: текст собирается в рабочем потоке из функций openspec_state ---

def state_view(change_id: str, folder: Path) -> dict:
    """Всё для вкладок состояния выбранного change: задачи, прогресс, ошибки, связи, расход."""
    archived = folder.parent == ARCHIVE
    return {
        "tasks": task_counts(folder),
        "progress": progress_text(change_id, folder, archived),
        "errors": error_reports(change_id),
        "relations": relations_text(change_id, archived),
        "spending": spending_text(change_id, archived),
    }


def progress_text(change_id: str, folder: Path, archived: bool) -> str:
    """Карточка change: этап, сессии исполнителя, токены, субагенты, стоимость и время в работе."""
    sp = spending(change_id)
    in_work = not archived and read_meta(change_id)["status"] == "in_progress"
    done, total = task_counts(folder)
    lines = [f"Задачи:     {done}/{total}"]
    if archived:
        lines.append("Этап:       в архиве")
    else:
        stage, next_stage = stage_now(change_id, folder, sp)
        lines += [f"Этап:       {stage}", f"Дальше:     {next_stage}"]
    if in_work:
        lines.append(f"Сейчас:     {sp['last_action'] or '—'}")
    lines.append(f"Сессии:     {sessions_text(sp['streams'], in_work)}")
    cache = f" (из них чтение кэша {100 * sp['cache_read'] // sp['executor']}%)" if sp["executor"] else ""
    lines.append(f"Токены:     исполнитель {human(sp['executor'])}{cache} · субагенты {human(sp['subagents'])}")
    lines.append(f"Субагенты:  {subagents_text(sp, review_rounds(folder))}")
    lines.append(f"Стоимость:  ${sp['cost']:.2f}" + (" (идущая сессия посчитается в конце)" if in_work else ""))
    if in_work and (spent := elapsed(change_id)):
        lines.append(f"В работе:   {spent}")
    for request in approvals.pending():
        if request["change"] == change_id:
            lines += ["", f"⏳ Ждёт подтверждения — {waiting_text(request)}", f"   {approval_what(request)}",
                      "   w — к запросам, ⏎ — целиком, y — разрешить, n — отклонить"]
    return "\n".join(lines)


# --- Запросы подтверждения исполнителя ---

def duration(seconds: int) -> str:
    return f"{seconds // 60} мин {seconds % 60:02d} с" if seconds >= 60 else f"{seconds} с"


def waiting_text(request: dict) -> str:
    waited, left = approvals.waiting_times(request)
    return f"ждёт {duration(waited)}, до отказа {duration(left)}"


def approval_what(request: dict) -> str:
    """Что просит исполнитель — целиком: автор решает по полной команде, а не по её началу."""
    return f"{request['tool_name']}: {approvals.requested(request)}"


def approval_text(request: dict) -> str:
    return f"{request['change'] or '—'} · {waiting_text(request)}\n{approval_what(request)}"


def request_details(request: dict) -> str:
    """Что просит исполнитель — целиком, по инструменту: правка «было → стало», содержимое файла, команда."""
    args = request["input"]
    match request["tool_name"]:
        case "Edit":
            return f"файл: {args.get('file_path')}\n\n{edit_text(args)}"
        case "MultiEdit":
            return f"файл: {args.get('file_path')}\n\n" + "\n\n".join(edit_text(e) for e in args.get("edits", []))
        case "Write":
            return f"файл: {args.get('file_path')}\n\n{args.get('content', '')}"
        case "Bash":
            about = f"\n\nописание: {args['description']}" if args.get("description") else ""
            return f"команда:\n{args.get('command', '')}{about}"
    return json.dumps(args, ensure_ascii=False, indent=2)


def edit_text(edit: dict) -> str:
    """Одна правка файла: было — строки с «-», стало — с «+»."""
    return "\n".join([*(f"- {line}" for line in edit.get("old_string", "").splitlines()),
                      *(f"+ {line}" for line in edit.get("new_string", "").splitlines())])


def sessions_text(streams: list[dict], in_work: bool) -> str:
    """Сессии исполнителя по порядку с моделью и effort; последняя у change в работе может ещё идти."""
    parts = [f"{n}-я {s['model'] or '—'} · {s['effort']}" + (" — идёт" if in_work and s["running"] and n == len(streams) else "")
             for n, s in enumerate(streams, 1)]
    return ", ".join(parts) or "ещё не было"


def subagents_text(sp: dict, rounds: int) -> str:
    """Идущий субагент с его effort, число законченных запусков и кругов ревью."""
    parts = []
    if sp["running"]:
        sub = sp["running"][-1]
        parts.append(f"идёт {sub['type']}" + (f" ({sub['effort']})" if sub.get("effort") else ""))
    parts.append(f"законченных запусков {sp['finished']}" if sp["finished"] else "законченных запусков нет")
    if rounds:
        parts.append(f"кругов ревью {rounds}")
    return " · ".join(parts)


def relation_state(state: str) -> str:
    return RELATION_RU.get(state, f"ждёт ({STATUS_RU.get(state, state)})")


def relations_text(change_id: str, archived: bool) -> str:
    """От чего change зависит, кто ждёт его, его группа по порядку и предупреждение об отменённом."""
    r = relations(change_id)
    lines = [f"⚠ зависит от отменённого: {', '.join(r['cancelled'])}", ""] if r["cancelled"] else []
    lines += [f"зависит от {dep} — {relation_state(st)}" for dep, st in r["depends"]] or ["зависимостей нет"]
    lines.append("")
    waiting = "зависит от него" if archived else "ждёт его"
    lines += [f"{waiting} {cid} — {relation_state(st)}" for cid, st in r["dependents"]] or ["его никто не ждёт"]
    if r["group"]:
        lines += ["", f"группа {r['group']} — частей {len(r['parts'])}:"]
        lines += [f"{'▶' if cid == change_id else ' '} {n}. {cid} — {relation_state(st)}"
                  for n, (cid, st) in enumerate(r["parts"], 1)]
    return "\n".join(lines)


def spending_text(change_id: str, archived: bool) -> str:
    """Записанные сессии change из stats.json и итог; у архивного — ещё сводка по всем сделанным, как make openspec_stats."""
    sp = change_spending(change_id)
    lines = [f"{n}. {s['model']} · {s['effort']} · {s['duration_s'] // 60} мин · исполнитель {human(s['executor_tokens'])}"
             f" · субагенты {human(s['subagent_tokens'])} · ${s['cost_usd']:.2f}" + (" · неудача" if s["error"] else "")
             for n, s in enumerate(sp["sessions"], 1)] or ["Записанных сессий нет: stats.json пишется после каждой сессии"]
    lines += ["", f"Итог: {sp['outcome']} · сессий {len(sp['sessions'])} · исполнитель {human(sp['executor'])}"
                  f" · субагенты {human(sp['subagents'])} · {sp['duration_s'] // 60} мин · ${sp['cost']:.2f}"]
    if archived:
        lines += ["", "Все сделанные changes (как make openspec_stats):", "", *report_lines()]
    return "\n".join(lines)


class Panel(ListView):
    """Список changes слева; стрелки и j/k не показываются в подсказке — они в помощи."""
    BINDINGS = [Binding("up,k", "cursor_up", "выше", show=False), Binding("down,j", "cursor_down", "ниже", show=False)]


class Row(ListItem):
    """Строка change. Ключ строки — его папка: в архиве один id бывает дважды, а активный — рядом с архивным."""
    def __init__(self, folder: Path, text: str):
        super().__init__(Label(text))
        self.folder = folder
        self.change_id = folder.name[DATE_PREFIX_LEN:] if folder.parent == ARCHIVE else folder.name


class DocView(VerticalScroll):
    """Прокрутка документа во вкладке."""
    BINDINGS = [Binding("up,k", "scroll_up", "выше", show=False), Binding("down,j", "scroll_down", "ниже", show=False),
                Binding("pageup", "page_up", "стр. выше", show=False), Binding("pagedown", "page_down", "стр. ниже", show=False)]


class ReportList(ListView):
    """Отчёты errors/ выбранного change, новые сверху; полный текст подсвеченного — под списком."""
    BINDINGS = [Binding("up,k", "cursor_up", "выше", show=False), Binding("down,j", "cursor_down", "ниже", show=False)]


class Report(ListItem):
    def __init__(self, report: dict):
        super().__init__(Label(fit(f"{report['time']} · {report['reason']}", 110), markup=False))
        self.text = report["text"]


class ApprovalList(ListView):
    """Запросы подтверждения исполнителя, старые сверху; y и n отвечают на подсвеченный, Enter открывает его целиком."""
    BINDINGS = [Binding("up,k", "cursor_up", "выше", show=False), Binding("down,j", "cursor_down", "ниже", show=False),
                Binding("enter", "app.open_request", "подробнее", show=False)]


class Approval(ListItem):
    def __init__(self, request: dict):
        super().__init__(Label(approval_text(request), markup=False))
        self.request_id = request["id"]

    def on_click(self, event) -> None:
        """Двойной щелчок открывает запрос целиком; одиночный только выбирает его."""
        if event.chain == 2:
            self.app.open_request_window(self.request_id)


class QueueLog(Log):
    """Хвост logs/queue.log: держится внизу, пока автор не прокрутил вверх."""
    BINDINGS = [Binding("up,k", "scroll_up", "выше", show=False), Binding("down,j", "scroll_down", "ниже", show=False),
                Binding("pageup", "page_up", "стр. выше", show=False), Binding("pagedown", "page_down", "стр. ниже", show=False),
                Binding("end", "scroll_end", "в конец", show=False)]


def help_text() -> str:
    """Группы клавиш для окна помощи, в разметке Textual: названия групп выделены, как номера вкладок."""
    return "\n\n".join(f"[b $text-warning]{group}[/]\n" + "\n".join(f"  {escape(keys):<10} {escape(what)}" for keys, what in rows)
                       for group, rows in HELP.items())


class HelpScreen(ModalScreen):
    """Все клавиши по группам; закрывается по esc или «?», фокус возвращается туда, где был."""
    BINDINGS = [Binding("escape,question_mark", "dismiss", "закрыть")]
    DEFAULT_CSS = """
    HelpScreen { align: center middle; }
    #help { width: 84; max-width: 100%; height: auto; max-height: 90%; border: round $accent; padding: 0 1;
            background: $surface; }
    """

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="help"):
            yield Static(help_text(), id="help-text")

    def on_mount(self) -> None:
        self.query_one("#help").border_title = "Клавиши · esc — закрыть"


class StartQueueScreen(ModalScreen):
    """Перед запуском фоновой очереди — режим подтверждений. Возвращает True (всё автоматически),
    False (вручную) или None (esc — не запускать)."""
    BINDINGS = [Binding("a", "choose(True)", "всё автоматически"), Binding("m", "choose(False)", "вручную"),
                Binding("escape", "dismiss", "не запускать")]

    def __init__(self, auto: bool):
        super().__init__()
        self.auto = auto

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="start-dialog"):
            yield Static("Как подтверждать запросы исполнителя?\n\n"
                         "Всё автоматически — как make openspec_approve_all. Опасное (git push, reset --hard, "
                         "смена ветки, sudo, rm -rf вне проекта, настройки .claude) всё равно ждёт ответа.\n"
                         "Вручную — как make openspec_approve_manual: каждый запрос ждёт ответа.", markup=False)
            with Horizontal(classes="buttons"):
                yield Button("Всё автоматически (a)", id="auto")
                yield Button("Вручную (m)", id="manual")

    def on_mount(self) -> None:
        self.query_one("#start-dialog").border_title = "Запустить фоновую очередь · esc — не запускать"
        self.query_one("#auto" if self.auto else "#manual", Button).focus()   # выбран текущий режим

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "auto")

    def action_choose(self, auto: bool) -> None:
        self.dismiss(auto)


class StatusScreen(ModalScreen):
    """Меню статуса: варианты с текстом коммита видны до нажатия. Возвращает выбранный статус
    только по «Закоммитить», иначе None; коммитит приложение."""
    BINDINGS = [*[Binding(key, f"pick('{status}')", label) for status, (key, label) in STATUS_MENU.items()],
                Binding("escape", "dismiss", "отмена")]

    def __init__(self, change_id: str, preview: dict):
        super().__init__()
        self.change_id, self.preview = change_id, preview
        self.messages = dict(preview["choices"])

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="status-dialog"):
            if self.preview["blocking"]:
                yield Static(f"Незакоммичены: {', '.join(self.preview['blocking'])}.\n"
                             "Сначала закоммитьте их — статус не меняется.", id="blocking", markup=False)
            else:
                yield OptionList(*[Option(f"{STATUS_MENU[status][0]}  {STATUS_MENU[status][1]}", id=status)
                                   for status in self.messages], id="choices")
                yield Static(id="commit-preview", markup=False)
            with Horizontal(classes="buttons"):
                if not self.preview["blocking"]:
                    yield Button("Закоммитить", id="commit", variant="primary")
                yield Button("Отмена", id="cancel")

    def on_mount(self) -> None:
        status = STATUS_RU.get(self.preview["status"], self.preview["status"])
        self.query_one("#status-dialog").border_title = f"{self.change_id}: статус сейчас {status} · esc — отмена"

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        lines = ["Будет коммит — только этот файл, без push:", f"  {CHANGES / self.change_id / 'meta.yaml'}",
                 f"  {self.messages[event.option.id]}"]
        if self.preview["meta_diff"]:
            lines += ["", "В коммит войдёт и незакоммиченная правка meta.yaml:",
                      *(f"  {line}" for line in self.preview["meta_diff"])]
        self.query_one("#commit-preview", Static).update("\n".join(lines))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.query_one("#commit", Button).focus()   # Enter на варианте только выбирает: коммит — кнопкой

    def offers(self, action: str) -> bool:
        """В подсказке — только статусы этого меню; когда коммит невозможен, только «отмена»."""
        return action == "dismiss" or any(action == f"pick('{status}')" for status in self.messages
                                          if not self.preview["blocking"])

    def action_pick(self, status: str) -> None:
        if status in self.messages and not self.preview["blocking"]:   # коммит невозможен — вариантов в окне нет
            choices = self.query_one("#choices", OptionList)
            choices.highlighted = choices.get_option_index(status)
            self.query_one("#commit", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "commit":
            choices = self.query_one("#choices", OptionList)
            self.dismiss(choices.get_option_at_index(choices.highlighted).id)
        else:
            self.dismiss(None)


class ApprovalScreen(ModalScreen):
    """Запрос исполнителя целиком. Возвращает allow, deny, auto (включить автоподтверждение и разрешить) или None.
    Пока окно открыто, приложение сообщает, ждёт ли исполнитель ещё (refresh_request)."""
    BINDINGS = [Binding("y", "answer('allow')", "разрешить"), Binding("n", "answer('deny')", "отклонить"),
                Binding("a", "answer('auto')", "разрешать всё автоматически"), Binding("escape", "dismiss", "закрыть")]

    def __init__(self, request: dict):
        super().__init__()
        self.request = request
        self.dangerous = is_dangerous(request["tool_name"], request["input"])
        self.waiting = True

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="request-dialog"):
            yield Static(self.header(), id="request-header", markup=False)
            with VerticalScroll(id="request-body"):
                yield Static(request_details(self.request), id="request-text", markup=False)
            if self.dangerous:
                yield Static("Опасное действие: оно всегда подтверждается вручную, автоподтверждение на него не действует.",
                             id="request-danger", markup=False)
            with Horizontal(classes="buttons"):
                yield Button("Разрешить (y)", id="allow", variant="success")
                yield Button("Отклонить (n)", id="deny", variant="error")
                if not self.dangerous:
                    yield Button("Разрешать всё автоматически (a)", id="auto")
                yield Button("Закрыть (esc)", id="close")

    def on_mount(self) -> None:
        self.query_one("#request-dialog").border_title = "Запрос исполнителя · esc — закрыть"
        self.query_one("#request-body").focus()   # стрелки прокручивают длинную правку

    def header(self) -> str:
        what = f"{self.request['change'] or '—'} · {self.request['tool_name']}"
        if not self.waiting:
            return f"{what}\nЗапрос больше не ждёт: исполнитель не дождался ответа или сессия кончилась"
        return f"{what}\n{waiting_text(self.request)}"

    def refresh_request(self, requests: list[dict]) -> None:
        if self.waiting and all(r["id"] != self.request["id"] for r in requests):
            self.waiting = False
            for button in self.query(Button):
                button.disabled = button.id != "close"
        self.query_one("#request-header", Static).update(self.header())

    def offers(self, action: str) -> bool:
        """Какие клавиши окна показать в подсказке: ответ — пока запрос ждёт, авто — только для неопасного."""
        if action == "dismiss":
            return True
        return self.waiting and not (self.dangerous and "auto" in action)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "close":
            self.dismiss(None)
        else:
            self.action_answer(event.button.id)

    def action_answer(self, verdict: str) -> None:
        if self.waiting and not (verdict == "auto" and self.dangerous):
            self.dismiss(verdict)


class PrioritySlider(Widget, can_focus=True):
    """Шкала приоритета: слева 0 (раньше), справа — позже. Стрелки ±1, home/end — края, щелчок ставит значение
    под курсором, колесо ±1. Значение, выставленное автором, уходит сообщением Changed; set() его не шлёт."""
    BINDINGS = [Binding("left", "move(-1)", "-1", show=False), Binding("right", "move(1)", "+1", show=False),
                Binding("home", "edge(False)", "к 0", show=False), Binding("end", "edge(True)", "к краю", show=False)]
    DEFAULT_CSS = """
    PrioritySlider { height: 1; margin: 1 0; }
    PrioritySlider:focus { background: $boost; }
    """

    class Changed(Message):
        def __init__(self, value: int):
            super().__init__()
            self.value = value

    class Typed(Message):
        """Автор начал набирать число на шкале — его продолжит поле."""
        def __init__(self, digit: str):
            super().__init__()
            self.digit = digit

    def __init__(self, value: int, **kwargs):
        super().__init__(**kwargs)
        self.value = value

    @property
    def top(self) -> int:
        return max(PRIORITY_SCALE, self.value)

    def set(self, value: int) -> None:
        self.value = value
        self.refresh()

    def change(self, value: int) -> None:
        self.set(max(0, value))
        self.post_message(self.Changed(self.value))

    def bar_width(self) -> int:
        return max(10, self.content_size.width - len(f"0  {self.top}") - 1)

    def render(self) -> Content:
        width = self.bar_width()
        mark = round(self.value / self.top * (width - 1))
        return Content.from_markup(f"0 [$accent]{'━' * mark}●[/]{'─' * (width - 1 - mark)} {self.top}")

    def action_move(self, step: int) -> None:
        self.change(self.value + step)

    def action_edge(self, end: bool) -> None:
        self.change(self.top if end else 0)

    def on_click(self, event) -> None:
        if spot := event.get_content_offset(self):
            position = min(max(spot.x - 2, 0), self.bar_width() - 1)   # шкала начинается после «0 »
            self.change(round(position / (self.bar_width() - 1) * self.top))

    def on_mouse_scroll_up(self) -> None:
        self.change(self.value - 1)

    def on_mouse_scroll_down(self) -> None:
        self.change(self.value + 1)

    def on_key(self, event) -> None:
        if event.character and event.character.isdigit():
            event.stop()
            self.post_message(self.Typed(event.character))


class PriorityScreen(ModalScreen):
    """Окно приоритета: поле и шкала держат одно значение, видно соседей среди ready и текст коммита.
    Возвращает новое число только по «Применить», иначе None; коммитит приложение."""
    BINDINGS = [Binding("plus,pageup", f"shift({-PRIORITY_STEP})", "приоритет↑"),
                Binding("minus,pagedown", f"shift({PRIORITY_STEP})", "приоритет↓"),
                Binding("escape", "dismiss", "отмена")]

    def __init__(self, change_id: str, current: int, ready: list[tuple[str, int]]):
        super().__init__()
        self.change_id, self.current = change_id, current
        self.ready = sorted((priority, cid) for cid, priority in ready)   # в этом порядке очередь берёт следующий
        self.message = commit_message(change_id, "приоритет ")
        self.value: int | None = current

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="priority-dialog"):
            yield Static("Приоритет — целое число от 0, меньше — раньше.", markup=False)
            yield Input(str(self.current), type="integer", id="priority-input")
            yield PrioritySlider(self.current, id="priority-slider")
            yield Static("шкала: ← → на 1, + - на 10, home end — края, щелчок, колесо; цифры — ввести число",
                         id="priority-keys", markup=False)
            yield Static(id="priority-preview", markup=False)
            with Horizontal(classes="buttons"):
                yield Button("Применить", id="apply", variant="primary")
                yield Button("Отмена", id="cancel")

    def on_mount(self) -> None:
        self.query_one("#priority-dialog").border_title = f"{self.change_id}: приоритет сейчас {self.current} · esc — отмена"
        self.query_one("#priority-slider").focus()
        self.show_value()

    def show_value(self) -> None:
        """Соседи в очереди, текст коммита и доступность «Применить» — по значению в поле."""
        apply = self.query_one("#apply", Button)
        if self.value is None:
            text, apply.disabled = "Нужно целое число от 0 — так приоритет не применится.", True
        elif self.value == self.current:
            text, apply.disabled = f"Приоритет уже {self.current} — менять нечего.", True
        else:
            text = "\n".join([self.place_in_queue(), "", "Будет коммит — только этот файл, без push:",
                              f"  {CHANGES / self.change_id / 'meta.yaml'}", f"  {self.message}{self.value}"])
            apply.disabled = False
        self.query_one("#priority-preview", Static).update(text)

    def place_in_queue(self) -> str:
        if not self.ready:
            return "Других changes ready нет."
        before = [f"{cid} ({p})" for p, cid in self.ready if (p, cid) < (self.value, self.change_id)]
        after = [f"{cid} ({p})" for p, cid in self.ready if (p, cid) > (self.value, self.change_id)]
        if not before:
            return f"Среди ready встанет первым, перед {after[0]}."
        if not after:
            return f"Среди ready встанет последним, после {before[-1]}."
        return f"Среди ready встанет после {before[-1]}, перед {after[0]}."

    def on_input_changed(self, event: Input.Changed) -> None:
        text = event.value.strip()
        self.value = int(text) if text.isdigit() else None
        if self.value is not None:
            self.query_one("#priority-slider", PrioritySlider).set(self.value)
        self.show_value()

    def on_priority_slider_changed(self, event: PrioritySlider.Changed) -> None:
        self.query_one("#priority-input", Input).value = str(event.value)

    def on_priority_slider_typed(self, event: PrioritySlider.Typed) -> None:
        field = self.query_one("#priority-input", Input)
        field.value = event.digit
        field.focus()
        field.cursor_position = len(field.value)

    def action_shift(self, step: int) -> None:
        slider = self.query_one("#priority-slider", PrioritySlider)
        slider.change(slider.value + step)

    def on_input_submitted(self) -> None:
        self.apply()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "apply":
            self.apply()
        else:
            self.dismiss(None)

    def apply(self) -> None:
        if not self.query_one("#apply", Button).disabled:
            self.dismiss(self.value)


class KeyHints(Static):
    """Подсказка клавиш внизу. Переносится только между подсказками, а пара «клавиша подпись» не разрывается:
    Textual переносит и по неразрывному пробелу, поэтому строки раскладываются здесь по ширине.
    Щелчок по подсказке выполняет её действие; место каждой подсказки запоминается при раскладке
    (ссылки разметки перекрасили бы клавишу в цвет подписи)."""
    DEFAULT_CSS = """
    KeyHints { height: auto; padding: 0 1; text-wrap: nowrap;
               background: $footer-background; color: $footer-description-foreground; }
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.hints: list[tuple[str, str, str]] = []        # (клавиша, подпись, действие приложения)
        self.spots: list[tuple[int, int, int, str]] = []   # (строка, начало, конец, действие) — для щелчка

    def show(self, hints: list[tuple[str, str, str]]) -> None:
        if hints != self.hints:
            self.hints = hints
            self.update(self.laid_out())

    def on_resize(self) -> None:
        self.update(self.laid_out())

    def laid_out(self) -> str:
        width = self.content_size.width or self.app.size.width
        lines, line, x = [], [], 0
        self.spots = []
        for key, label, action in self.hints:
            size = cell_len(f"{key} {label}")
            if line and x + HINT_GAP + size > width:
                lines.append(line)
                line, x = [], 0
            x += HINT_GAP if line else 0
            self.spots.append((len(lines), x, x + size, action))
            x += size
            line.append(f"[b $footer-key-foreground]{escape(key)}[/] {escape(label)}")
        return "\n".join((" " * HINT_GAP).join(hints) for hints in [*lines, line] if hints)

    async def on_click(self, event) -> None:
        if spot := event.get_content_offset(self):
            for y, start, end, action in self.spots:
                if y == spot.y and start <= spot.x < end:
                    await self.app.run_action(action)


class QueueTui(App):
    TITLE = "Очередь OpenSpec"
    CSS = """
    #left { width: 44; }
    #docs { width: 1fr; }
    #queue, Panel { border: round $foreground 30%; border-title-align: left; padding: 0 1; }
    #queue { height: auto; }
    Panel { height: 1fr; }
    Panel:focus, DocView:focus { border: round $accent; }
    Label { text-wrap: nowrap; }
    DocView, QueueLog { border: round $foreground 30%; }
    QueueLog:focus, ReportList:focus { border: round $accent; }
    ReportList { height: auto; max-height: 8; border: round $foreground 30%; }
    #progress-bar { margin: 1 1 0 1; }
    ApprovalList { height: auto; max-height: 16; border: round $warning; border-title-align: left; }
    ApprovalList:focus { border: round $accent; }
    ApprovalList Label { text-wrap: wrap; }
    #status-line { height: auto; max-height: 4; padding: 0 1; background: $panel; }
    #banner { height: 1; padding: 0 1; background: $boost; }
    StartQueueScreen, StatusScreen, ApprovalScreen, PriorityScreen { align: center middle; }
    .dialog { width: 96; max-width: 100%; height: auto; max-height: 90%; border: round $accent; padding: 0 1;
              background: $surface; }
    .dialog .buttons { height: auto; margin-top: 1; }
    .dialog Button { margin-right: 2; }
    #choices { height: auto; margin-bottom: 1; }
    #request-body { height: auto; max-height: 24; margin-top: 1; border: round $foreground 30%; }
    #request-danger { color: $text-warning; margin-top: 1; }
    """
    # Порядок — порядок подсказки внизу; подписи короткие, чтобы в 80 колонок хватило двух строк.
    # Навигация, вкладки и панели в подсказке не показываются — они в помощи
    BINDINGS = [
        Binding("c", "focus_panel('changes')", "Changes", show=False),
        Binding("a", "focus_panel('archive')", "Архив", show=False),
        Binding("d", "focus_document", "документ", show=False),
        *[Binding(str(n), f"open_tab('{tab}')", title, show=False) for n, (tab, title) in enumerate(TABS.items(), 1)],
        Binding("x", "status_menu", "статус"),
        Binding("p", "priority_menu", "приоритет"),
        Binding("l", "open_log", "лог"),
        Binding("e", "open_report", "отчёт"),
        Binding("s", "start_queue", "запустить очередь"),
        Binding("S", "stop_queue", "остановить очередь"),
        Binding("w", "focus_approvals", "запросы"),
        Binding("enter", "open_request", "подробнее"),
        Binding("y", "answer('allow')", "разрешить"),
        Binding("n", "answer('deny')", "отклонить"),
        Binding("u", "toggle_auto", "автоподтверждение"),
        Binding("h", "open_history", "история решений"),
        Binding("question_mark", "help", "помощь"),
        Binding("q", "quit", "выход"),
    ]

    def __init__(self):
        super().__init__()
        self.selected: str | None = None                # id выбранного change: переживает переезд в архив
        self.selected_folder: Path | None = None        # папка, из которой его выбрали
        self.shown: dict[str, tuple] = {}               # вкладка → подпись показанного документа (первым — id change)
        self.scroll: dict[tuple[str, str], float] = {}  # (id change, вкладка) → прокрутка, переживает смену выбора
        self.queue_log = LogTail(LOGS / "queue.log")
        self.reading = False                            # вкладки состояния читаются в рабочем потоке
        self.read_again = False                         # выбор сменился во время чтения — прочитать ещё раз
        self.reports_shown: tuple = ()                  # (id change, пути отчётов) в списке «Ошибки»
        self.acting = False                             # коммит или make идёт в рабочем потоке — второе действие ждёт
        # Подсказке клавиш — без чтения файлов: id активного change → статус в списке (с «draft, пишется») и приоритет
        self.statuses: dict[str, str] = {}
        self.priorities: dict[str, int] = {}
        self.queue_running = False
        self.work_stage: tuple[str | None, str] = (None, "")   # change в работе у очереди и его этап — для индикатора
        self.shown_pid: int | None = None               # индикатору: PID очереди и число ждущих запросов
        self.waiting = 0

    def compose(self) -> ComposeResult:
        yield Static(id="banner")                        # индикатор фоновой очереди: виден при любой вкладке
        with Horizontal():
            with Vertical(id="left"):
                yield Static(id="queue", markup=False)   # в тексте ошибки YAML бывают скобки разметки
                yield ApprovalList(id="approvals")
                yield Panel(id="changes")
                yield Panel(id="archive")
            with TabbedContent(id="docs"):
                for tab in DOC_TABS:
                    with TabPane(tab_title(tab), id=tab):
                        yield DocView(Markdown(), id=f"{tab}-view")
                with TabPane(tab_title("progress"), id="progress"):
                    yield ProgressBar(id="progress-bar", show_eta=False)
                    yield DocView(Static(id="progress-text", markup=False), id="progress-view")
                with TabPane(tab_title("errors"), id="errors"):
                    yield ReportList(id="errors-view")
                    yield DocView(Static(NO_ERRORS, id="errors-text", markup=False), id="errors-text-view")
                for tab in ("relations", "spending"):
                    with TabPane(tab_title(tab), id=tab):
                        yield DocView(Static(id=f"{tab}-text", markup=False), id=f"{tab}-view")
                with TabPane(tab_title("log"), id="log"):
                    yield QueueLog(id="log-view", max_lines=5000)
        yield Static(id="status-line", markup=False)     # в тексте ошибки git бывают скобки разметки
        yield KeyHints(id="keys")

    async def on_mount(self) -> None:
        self.query_one("#queue").border_title = "Очередь"
        self.query_one("#approvals").border_title = "⏳ Ждут подтверждения"
        self.query_one("#changes").border_title = "Changes"
        self.query_one("#archive").border_title = "Архив"
        self.query_one("#errors-view").display = False   # список появится с первым отчётом
        self.query_one("#approvals").display = False     # и запросы — с первым запросом
        changes = self.query_one("#changes", Panel)
        changes.focus()
        await self.reload()
        self.set_interval(REFRESH_S, self.reload)

    # --- Обновление: собрать состояние, обновить панели, обновить открытую вкладку ---

    async def reload(self) -> None:
        if not self.is_running:   # таймер успел сработать, пока интерфейс закрывается: экрана уже нет
            return
        try:
            changes = ordered_active()
            self.statuses = {cid: list_status(cid, meta) for cid, meta in changes}
            self.priorities = {cid: meta["priority"] for cid, meta in changes}
            positions = group_positions({**archived_metas(), **dict(changes)})
            requests = approvals.pending()
            self.show_queue(requests)
            await self.show_approvals(requests)
            if isinstance(self.screen, ApprovalScreen):
                self.screen.refresh_request(requests)
            await self.fill(self.query_one("#changes", Panel), self.change_rows(changes, positions))
            await self.fill(self.query_one("#archive", Panel), self.archive_rows(positions))
            await self.select_if_nothing_selected()
            await self.show_open_tab()
        except READ_ERRORS as error:
            self.query_one("#queue", Static).update(f"⚠ обновление пропущено:\n{error}")
        self.refresh_state_tabs()
        self.show_hints()

    def show_queue(self, requests: list[dict]) -> None:
        pid = self.shown_pid = queue_pid()
        self.waiting = len(requests)
        self.queue_running = bool(pid)
        self.query_one("#queue", Static).update(
            fit(f"Фоновая очередь: работает, PID {pid}" if pid else "Фоновая очередь: не запущена") + "\n"
            + fit(f"Следующий: {next_ready() or 'нет готовых'}") + "\n"
            + ("⚡ подтверждения автоматически\n  (кроме опасных)" if approvals.is_auto() else "Подтверждения: вручную"))
        self.show_banner()

    def show_banner(self) -> None:
        """Строка вверху: работает ли очередь, над чем и на каком этапе, режим подтверждений, сколько запросов ждут.
        Перерисовывается и после чтения этапа в рабочем потоке, не дожидаясь следующего обновления."""
        self.query_one("#banner", Static).update(self.banner_text(self.shown_pid, self.waiting))

    def banner_text(self, pid: int | None, waiting: int) -> str:
        """Разметка Textual: красное — внимание (очередь стоит, исполнителю разрешено всё), зелёное — всё штатно."""
        mode = "подтверждения: " + ("[b $text-error]⚡ авто[/]" if approvals.is_auto() else "[b $text-success]вручную[/]")
        if not pid:
            return f"[b $text-error]○ Очередь не запущена[/] · s — запустить · {mode}"
        work = self.change_in_work()
        if work is None:
            doing = "ждёт готовых changes"
        else:
            stage = self.work_stage[1] if self.work_stage[0] == work else "…"
            doing = " · ".join([f"{work}: {stage}", *([spent] if (spent := elapsed(work)) else [])])
        return f"[b $text-success]● Очередь работает[/] · PID {pid} · {escape(doing)} · {mode} · ждут: {waiting}"

    def change_in_work(self) -> str | None:
        return next((cid for cid, status in self.statuses.items() if status == "in_progress"), None)

    async def show_approvals(self, requests: list[dict]) -> None:
        """Список запросов перестраивается, только если сменились сами запросы; время ожидания — на каждом обновлении."""
        listing = self.query_one("#approvals", ApprovalList)
        items = list(listing.query(Approval))
        if [i.request_id for i in items] == [r["id"] for r in requests]:
            for item, request in zip(items, requests):
                item.query_one(Label).update(approval_text(request))
            return
        highlighted = listing.highlighted_child.request_id if isinstance(listing.highlighted_child, Approval) else None
        ids = [r["id"] for r in requests]
        with listing.prevent(ListView.Highlighted):
            await listing.clear()
            await listing.extend(Approval(r) for r in requests)
            if requests:
                listing.index = ids.index(highlighted) if highlighted in ids else 0
        if not requests and listing.has_focus:   # ответили на последний: фокус не должен пропасть вместе со списком
            self.query_one("#changes", Panel).focus()
        listing.display = bool(requests)

    @staticmethod
    def change_rows(changes: list[tuple[str, dict]], positions: dict[str, str]) -> list[tuple[Path, str]]:
        rows = []
        for cid, meta in changes:
            details = [STATUS_RU.get(status := list_status(cid, meta), status),
                       *([positions[cid]] if cid in positions else []), percent_done(CHANGES / cid)]
            rows.append((CHANGES / cid, fit(cid) + "\n" + fit("  " + " · ".join(details))))
        return rows

    @staticmethod
    def archive_rows(positions: dict[str, str]) -> list[tuple[Path, str]]:
        rows = []
        for folder in archived_folders():
            cid, day = folder.name[DATE_PREFIX_LEN:], folder.name[:DATE_PREFIX_LEN - 1]
            details = [day, *([positions[cid]] if cid in positions else []), percent_done(folder)]
            rows.append((folder, fit(cid) + "\n" + fit("  " + " · ".join(details))))
        return rows

    @staticmethod
    async def fill(panel: Panel, rows: list[tuple[Path, str]]) -> None:
        """Обновить список, сохранив выделенный change по его папке, а не по позиции.
        Перестройка списка не меняет выбор: выбирает только автор клавишами."""
        items = list(panel.query(Row))
        folders = [folder for folder, _ in rows]
        if [r.folder for r in items] == folders:
            for item, (_, text) in zip(items, rows):
                item.query_one(Label).update(text)
            return
        highlighted = panel.highlighted_child.folder if isinstance(panel.highlighted_child, Row) else None
        old_index = panel.index or 0
        with panel.prevent(ListView.Highlighted):
            await panel.clear()
            await panel.extend(Row(folder, text) for folder, text in rows)
            if rows:
                panel.index = folders.index(highlighted) if highlighted in folders else min(old_index, len(rows) - 1)

    async def show_open_tab(self) -> None:
        """Перечитать открытую вкладку документа, только если сменился change или файл; прокрутка сохраняется."""
        tab = self.query_one("#docs", TabbedContent).active
        if tab not in DOC_TABS:
            return
        signature, text = document(self.selected, self.current_folder(), tab)
        if signature == self.shown.get(tab):
            return
        view = self.query_one(f"#{tab}-view", DocView)
        same_change = self.shown.get(tab, (None,))[0] == self.selected
        y = view.scroll_y if same_change else self.scroll.get((self.selected, tab), 0)
        await view.query_one(Markdown).update(text)
        self.shown[tab] = signature
        view.call_after_refresh(view.scroll_to, y=y, animate=False)

    def refresh_state_tabs(self) -> None:
        """Перечитать вкладки состояния и лог в рабочем потоке. Чтение не дублируется:
        если выбор сменился, пока идёт чтение, следующее начнётся сразу после него."""
        if self.reading:
            self.read_again = True
            return
        self.reading = True
        self.read_state(self.selected, self.current_folder())

    @work(thread=True)
    def read_state(self, change_id: str | None, folder: Path | None) -> None:
        """Рабочий поток: дочитать лог очереди и потоки сессий; показ — в основном потоке (show_state)."""
        log, view = [], {}
        try:
            log = self.queue_log.new_lines()
            view = state_view(change_id, folder) if change_id else {}
            if work := self.change_in_work():   # этап для индикатора: поток сессии читается здесь, не в основном потоке
                self.work_stage = (work, stage_now(work, CHANGES / work, spending(work))[0])
        except READ_ERRORS as error:
            view = {"error": f"⚠ обновление пропущено:\n{error}"}
        self.call_from_thread(self.show_state, change_id, log, view)

    async def show_state(self, change_id: str | None, log: list[str], view: dict) -> None:
        if not self.is_running:
            return
        self.query_one("#log-view", QueueLog).write_lines(log)
        self.show_banner()
        if change_id == self.selected and "error" in view:
            for tab in ("progress", "relations", "spending", "errors"):
                self.query_one(f"#{tab}-text", Static).update(view["error"])
            self.reports_shown = ()   # следующее удачное чтение покажет отчёты заново
        elif change_id == self.selected and view:
            done, total = view["tasks"]
            self.query_one("#progress-bar", ProgressBar).update(total=max(total, 1), progress=done)
            for tab in ("progress", "relations", "spending"):
                self.query_one(f"#{tab}-text", Static).update(view[tab])
            await self.show_reports(change_id, view["errors"])
        self.reading = False
        if self.read_again:
            self.read_again = False
            self.refresh_state_tabs()

    async def show_reports(self, change_id: str, reports: list[dict]) -> None:
        """Список отчётов «Ошибки» перестраивается, только если отчёты сменились: подсветка остаётся."""
        signature = (change_id, *(r["path"] for r in reports))
        if signature == self.reports_shown:
            return
        self.reports_shown = signature
        listing = self.query_one("#errors-view", ReportList)
        await listing.clear()
        await listing.extend(Report(r) for r in reports)
        listing.display = bool(reports)
        if reports:
            listing.index = 0
        self.query_one("#errors-text", Static).update(reports[0]["text"] if reports else NO_ERRORS)
        self.show_hints()

    async def clear_state_tabs(self) -> None:
        """Выбран другой change: пока его состояние читается, во вкладках не должно остаться прежнего."""
        self.query_one("#progress-bar", ProgressBar).update(total=1, progress=0)
        for tab in ("progress", "relations", "spending", "errors"):
            self.query_one(f"#{tab}-text", Static).update("читаю…")
        await self.query_one("#errors-view", ReportList).clear()
        self.reports_shown = ()

    # --- Выбор change ---

    async def select(self, item: ListItem | None) -> None:
        if not isinstance(item, Row) or item.folder == self.selected_folder:
            return
        self.remember_scroll()
        self.selected, self.selected_folder = item.change_id, item.folder
        await self.show_open_tab()
        await self.clear_state_tabs()
        self.refresh_state_tabs()
        self.show_hints()

    def current_folder(self) -> Path | None:
        """Папка выбранного change; если очередь перенесла его в архив, пока он открыт, — новая папка."""
        if self.selected_folder is None or self.selected_folder.exists():
            return self.selected_folder
        return change_dir(self.selected)

    async def select_if_nothing_selected(self) -> None:
        """Список был пуст и наполнился: выбрать подсвеченный change, иначе стрелки при одной строке его не выберут."""
        if self.selected is None and isinstance(self.focused, Panel):
            await self.select(self.focused.highlighted_child)

    def remember_scroll(self) -> None:
        """Прокрутка каждой вкладки — тому change, чей документ в ней сейчас (не перечитанные лежат от прошлых)."""
        for tab, signature in self.shown.items():
            if signature[0] is not None:
                self.scroll[(signature[0], tab)] = self.query_one(f"#{tab}-view", DocView).scroll_y

    async def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if isinstance(event.item, Report):
            self.query_one("#errors-text", Static).update(event.item.text)
        elif event.list_view.has_focus:
            await self.select(event.item)

    async def on_descendant_focus(self, event) -> None:
        if isinstance(event.widget, Panel):
            await self.select(event.widget.highlighted_child)
        self.show_hints()

    # --- Подсказка клавиш: только то, что сейчас сработает ---

    def show_hints(self) -> None:
        """Подсказка внизу: клавиши главного экрана, применимые сейчас, а пока открыто окно — клавиши окна."""
        bar = self.query(KeyHints)
        if not bar:   # интерфейс закрывается: экрана с подсказкой и списками уже нет
            return
        if isinstance(self.screen, ModalScreen):
            offers = getattr(self.screen, "offers", lambda action: True)
            keys = {}   # у привязки бывает несколько клавиш: в подсказке — первая
            for b in Binding.make_bindings(self.screen.BINDINGS):
                if offers(b.action):
                    keys.setdefault(b.action, (self.get_key_display(b), b.description, f"screen.{b.action}"))
            hints = list(keys.values())
        else:
            hints = [(self.get_key_display(b), b.description, b.action)
                     for b in self.BINDINGS if b.show and self.applies(b.action)]
        bar.first().show(hints)

    def applies(self, action: str) -> bool:
        """Сработает ли действие сейчас — по фокусу, выбранному change и состоянию очереди.
        Решает только, что показать в подсказке: нажатая клавиша по-прежнему сама объясняет отказ."""
        action = action.partition("(")[0]
        on_requests = isinstance(self.focused, ApprovalList)
        if action in ("help", "quit", "toggle_auto"):
            return True
        if action in ("answer", "open_request", "open_history"):
            return on_requests
        if on_requests:
            return False
        match action:
            case "status_menu":
                return self.selected_is_changeable()
            case "priority_menu":
                return self.selected_is_changeable()
            case "open_log":
                return bool(self.selected) and (LOGS / f"{self.selected}.log").exists()
            case "open_report":
                return len(self.reports_shown) > 1 and self.reports_shown[0] == self.selected
            case "start_queue":
                return not self.queue_running
            case "stop_queue":
                return self.queue_running
            case "focus_approvals":
                return self.query_one("#approvals", ApprovalList).display
        return True

    def selected_is_changeable(self) -> bool:
        """Статус и приоритет меняются у активного change, который не в работе у очереди и не дописывается,
        и только когда фокус не в «Архиве»."""
        folder = self.current_folder() if self.selected else None
        return (folder is not None and folder.parent == CHANGES and (self.focused is None or self.focused.id != "archive")
                and self.statuses.get(self.selected) not in (None, "in_progress", "draft_writing"))

    def action_help(self) -> None:
        self.open_dialog(HelpScreen(), lambda _: None)

    def open_dialog(self, screen: ModalScreen, then) -> None:
        """Окно поверх интерфейса; then получает его ответ. Закрытое окно возвращает фокус без события фокуса —
        поэтому подсказка пересобирается здесь."""
        async def closed(result) -> None:
            self.call_after_refresh(self.show_hints)
            if inspect.isawaitable(outcome := then(result)):
                await outcome
        self.push_screen(screen, callback=closed)
        self.call_after_refresh(self.show_hints)

    async def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        await self.show_open_tab()

    # --- Клавиши ---

    def action_focus_panel(self, panel: str) -> None:
        self.query_one(f"#{panel}", Panel).focus()

    def action_open_tab(self, tab: str) -> None:
        self.query_one("#docs", TabbedContent).active = tab

    def action_focus_document(self) -> None:
        """Фокус в открытую вкладку; во «Ошибках» — в список отчётов, а без отчётов — в текст."""
        tab = self.query_one("#docs", TabbedContent).active
        view = self.query_one(f"#{tab}-view")
        (view if view.display else self.query_one("#errors-text-view")).focus()

    # --- Действия: итог и причина отказа — в строке состояния ---

    def say(self, text: str) -> None:
        self.query_one("#status-line", Static).update(text)

    def action_status_menu(self) -> None:
        """Меню статуса. git status для него — в рабочем потоке, окно открывается, когда тот готов."""
        if (change_id := self.change_for_meta()) and self.begin(f"смотрю, что можно сделать с {change_id}…"):
            self.preview_status(change_id)

    @work(thread=True)
    def preview_status(self, change_id: str) -> None:
        try:
            preview = status_preview(change_id)
        except READ_ERRORS as failed:   # битый meta.yaml, сбой git — интерфейс не падает
            self.call_from_thread(self.finish_action, f"⚠ {change_id}: {failed}")
            return
        self.call_from_thread(self.open_status_menu, change_id, preview)

    def open_status_menu(self, change_id: str, preview: dict) -> None:
        self.acting = False
        self.say("")
        self.open_dialog(StatusScreen(change_id, preview), lambda status: self.commit_chosen_status(change_id, status))

    def commit_chosen_status(self, change_id: str, status: str | None) -> None:
        if status and self.begin(f"коммичу meta.yaml {change_id}…"):
            self.commit_meta(change_id, lambda cid: commit_status(cid, status))

    def action_priority_menu(self) -> None:
        if change_id := self.change_for_meta():
            ready = [(cid, self.priorities[cid]) for cid, status in self.statuses.items()
                     if status == "ready" and cid != change_id]
            self.open_dialog(PriorityScreen(change_id, self.priorities[change_id], ready),
                             lambda priority: self.commit_chosen_priority(change_id, priority))

    def commit_chosen_priority(self, change_id: str, priority: int | None) -> None:
        if priority is not None and self.begin(f"коммичу meta.yaml {change_id}…"):
            self.commit_meta(change_id, lambda cid: commit_priority(cid, priority))

    def change_for_meta(self) -> str | None:
        """Выбранный change, если его статус и приоритет можно менять; иначе причина — в строке состояния."""
        folder = self.current_folder() if self.selected else None
        if folder is None or folder.parent != CHANGES:
            self.say("⚠ статус и приоритет меняются только у активного change: выберите его в «Changes»")
        elif self.statuses.get(self.selected) == "in_progress":
            self.say(f"⚠ {self.selected} в работе у очереди — статус снимается остановкой очереди (S), приоритет — после неё")
        else:
            return self.selected
        return None

    def begin(self, doing: str) -> bool:
        """Начать действие в рабочем потоке, если прошлое уже закончилось."""
        if self.acting:
            self.say("⚠ прошлое действие ещё идёт — дождитесь его итога")
            return False
        self.acting = True
        self.say(doing)
        return True

    @work(thread=True)
    def commit_meta(self, change_id: str, commit) -> None:
        try:
            result = f"✓ {commit(change_id)}"
        except ChangeRefused as refused:
            result = f"⚠ {refused}"
        except READ_ERRORS as failed:   # битый meta.yaml, сбой git, нет доступа к файлу — интерфейс не падает
            result = f"⚠ {change_id}: {failed}"
        self.call_from_thread(self.finish_action, result)

    async def finish_action(self, result: str) -> None:
        """Действие в рабочем потоке закончилось: показать итог и сразу перечитать состояние."""
        self.acting = False
        self.say(result)
        await self.reload()

    def action_start_queue(self) -> None:
        if pid := queue_pid():
            self.say(f"Очередь уже работает, PID {pid} — вторая не запускается")
            self.show_queue(approvals.pending())
        else:
            self.open_dialog(StartQueueScreen(approvals.is_auto()), self.start_queue_in_mode)

    def start_queue_in_mode(self, auto: bool | None) -> None:
        """Режим подтверждений ставится до запуска: первый же запрос исполнителя попадёт в выбранный режим."""
        if auto is not None:
            approvals.set_auto(auto)
            self.run_make("openspec_apply_background", "запускаю фоновую очередь…")

    def action_stop_queue(self) -> None:
        if queue_pid():
            self.run_make("openspec_apply_stop", "останавливаю очередь…")
        else:
            self.say("Очередь не запущена")
            self.show_queue(approvals.pending())

    def run_make(self, target: str, doing: str) -> None:
        """Очередь запускается и останавливается теми же целями make, что и из терминала."""
        if self.begin(doing):
            self.make_in_background(target)

    @work(thread=True)
    def make_in_background(self, target: str) -> None:
        try:
            done = subprocess.run(["make", "--no-print-directory", target], capture_output=True, text=True)
            output = (done.stdout + done.stderr).strip() or f"make {target}: код {done.returncode}"
        except OSError as failed:   # нет make
            output = f"⚠ make {target}: {failed}"
        self.call_from_thread(self.finish_action, output)

    def action_open_log(self) -> None:
        if self.selected:
            self.open_file(LOGS / f"{self.selected}.log", f"У {self.selected} ещё нет лога: очередь его не брала")

    def action_open_report(self) -> None:
        if self.selected:
            reports = error_reports(self.selected)
            self.open_file(reports[0]["path"] if reports else None, f"У {self.selected} нет отчётов об ошибках")

    def action_open_history(self) -> None:
        self.open_file(approvals.HISTORY, "Решений по подтверждениям ещё не было")

    def open_file(self, path: Path | None, missing: str) -> None:
        """Файл — в редакторе из $EDITOR на время приостановки интерфейса, без него — приложением по умолчанию."""
        if path is None or not path.exists():
            self.say(missing)
            return
        editor = os.environ.get("EDITOR")
        try:
            if not editor:
                done = subprocess.run(["open", str(path)], capture_output=True, text=True)
                self.say(f"Открыт {path}" if done.returncode == 0 else f"⚠ open {path}: {done.stderr.strip()}")
                return
            try:
                with self.suspend():
                    subprocess.run([*shlex.split(editor), str(path)])
            except SuspendNotSupported:   # терминал без приостановки (тесты): редактор идёт рядом с интерфейсом
                subprocess.run([*shlex.split(editor), str(path)], capture_output=True)
        except (OSError, ValueError) as failed:   # нет программы из $EDITOR или open, незакрытая кавычка в $EDITOR
            self.say(f"⚠ не открыл {path}: {failed}")
            return
        self.say(f"Закрыт {path}")

    def action_focus_approvals(self) -> None:
        listing = self.query_one("#approvals", ApprovalList)
        if listing.display:
            listing.focus()
        else:
            self.say("Запросов подтверждения нет")

    async def action_answer(self, verdict: str) -> None:
        """Ответ на подсвеченный запрос — тот же, что make openspec_approve и make openspec_deny с ID."""
        chosen = self.query_one("#approvals", ApprovalList).highlighted_child
        if isinstance(chosen, Approval):
            await self.reply_to(chosen.request_id, verdict)
        else:
            self.say("Запросов подтверждения нет")

    async def reply_to(self, request_id: str, verdict: str) -> None:
        try:
            self.say(approvals.reply(verdict, request_id))
        except LookupError as gone:   # исполнитель не дождался: таймаут или сессия кончилась
            self.say(f"⚠ {gone}")
        await self.reload()

    def action_open_request(self) -> None:
        """Enter открывает запрос, только когда фокус в списке запросов: в документе и логе Enter ничего не делает."""
        if not isinstance(self.focused, ApprovalList):
            return
        chosen = self.query_one("#approvals", ApprovalList).highlighted_child
        if isinstance(chosen, Approval):
            self.open_request_window(chosen.request_id)
        else:
            self.say("Запросов подтверждения нет")

    def open_request_window(self, request_id: str) -> None:
        request = next((r for r in approvals.pending() if r["id"] == request_id), None)
        if request is None:
            self.say("⚠ запрос больше не ждёт ответа")
        else:
            self.open_dialog(ApprovalScreen(request), lambda verdict: self.answer_from_window(request_id, verdict))

    async def answer_from_window(self, request_id: str, verdict: str | None) -> None:
        """Ответ из окна запроса; «разрешать всё автоматически» — как make openspec_approve_all и разрешить этот."""
        if verdict == "auto":
            approvals.set_auto(True)
            verdict = "allow"
        if verdict:
            await self.reply_to(request_id, verdict)

    async def action_toggle_auto(self) -> None:
        self.say(approvals.set_auto(not approvals.is_auto()))
        await self.reload()


if __name__ == "__main__":
    # git status только читает: без необязательных блокировок он не обновляет .git/index
    os.environ.setdefault("GIT_OPTIONAL_LOCKS", "0")
    QueueTui().run()
