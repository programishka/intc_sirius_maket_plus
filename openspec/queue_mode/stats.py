#!/usr/bin/env python3
"""Прогресс и расход очереди OpenSpec changes.

Запускать из корня репозитория через venv проекта (нужен PyYAML):
  ./venv/bin/python openspec/queue_mode/stats.py <команда>

  stats.py progress [--watch]          — полосы прогресса changes (--watch: обновлять раз в 2 с)
  stats.py report                      — расход по changes со stats.json: токены, ревью, стоимость
  stats.py record <id> <поток> <модель> <effort>
                                       — дописать сессию исполнителя в stats.json change
  stats.py finish <id> <итог>          — записать итог change (archived | failed)

Поток сессии — вывод `claude -p --output-format stream-json --verbose`:
logs/<id>.<N>-<effort>.jsonl. Токены — все обработанные, включая чтение и запись кэша.
"""
import json
import re
import shutil
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path

# Без __pycache__: иначе он появляется в рабочем дереве.
sys.dont_write_bytecode = True

from openspec_state import (  # noqa: E402
    CHANGES, LOGS, QUEUE_STAGES, archived_ids, blockers, change_dir, elapsed, error_reports, has_uncommitted, human,
    load_stats, ordered_active, read_meta, report_lines, review_rounds, short_path, spending, stage_now,
    summarize_session, task_counts,
)

BAR_WIDTH = 20


# --- stats.json change -----------------------------------------------------

def save_stats(change_id: str, stats: dict) -> None:
    f = change_dir(change_id) / "stats.json"
    f.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_record(change_id: str, stream: str, model: str, effort: str) -> None:
    """Сессия кончилась: её расход — в stats.json, её последний ответ — в человеческий лог."""
    s = summarize_session(Path(stream))
    r = s["result"] or {}
    stats = load_stats(change_id)
    stats["sessions"].append({
        "model": model,
        "effort": effort,
        "finished": datetime.now().isoformat(timespec="seconds"),
        "duration_s": round(r.get("duration_ms", 0) / 1000),
        "turns": r.get("num_turns"),
        "cost_usd": round(r.get("total_cost_usd", 0), 4),
        "executor_tokens": s["executor_tokens"],
        "executor_cache_read": s["executor_cache_read"],
        "subagents": [{k: v for k, v in a.items() if k != "running"} for a in s["subagents"]],
        "error": bool(r.get("is_error")) or not r,
    })
    save_stats(change_id, stats)
    with open(LOGS / f"{change_id}.log", "a", encoding="utf-8") as log:
        log.write(f"=== model={model} effort={effort} ===\n{r.get('result', '(сессия оборвалась без итога)')}\n\n")


def cmd_finish(change_id: str, outcome: str) -> None:
    folder = change_dir(change_id)
    stats = load_stats(change_id)
    done, total = task_counts(folder)
    stats.update(
        group=read_meta(change_id)["group"],
        outcome=outcome,
        tasks=f"{done}/{total}",
        review_rounds=review_rounds(folder),
        finished=datetime.now().isoformat(timespec="seconds"),
    )
    save_stats(change_id, stats)


# --- Прогресс --------------------------------------------------------------

# Мигающий кусок строки: метки ставятся после выравнивания по ширине, чтобы не сбить рамку,
# и при выводе заменяются инверсией (фон и текст меняются местами) через кадр.
BLINK_ON, BLINK_OFF = "\x01", "\x02"


def show_frame(text: str, lit: bool) -> str:
    return text.replace(BLINK_ON, "\033[7m" if lit else "").replace(BLINK_OFF, "\033[27m" if lit else "")


def since_text(iso: str | None) -> str:
    """Сколько идёт команда: «2:41» от отметки времени события потока."""
    if not iso:
        return ""
    seconds = int(time.time() - datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())
    return f" · {seconds // 60}:{seconds % 60:02d}"


def bar(done: int, total: int, width: int = BAR_WIDTH) -> str:
    filled = round(width * done / total) if total else 0
    return "[" + "█" * filled + "░" * (width - filled) + "]"


def fit(text: str, width: int) -> str:
    """Строка ровно в width символов: длинная обрезается с «…», короткая добивается пробелами."""
    return text[:width - 1] + "…" if len(text) > width else text.ljust(width)


STATUS_RU = {"draft": "draft", "postponed": "отложен", "cancelled": "отменён", "failed": "не получился"}


def lit(line: str, segment: str) -> str:
    """Пометить кусок уже выровненной строки как мигающий; не влез в строку — строка без мигания."""
    at = line.find(segment)
    return line if at < 0 or not segment else (
        line[:at] + BLINK_ON + segment + BLINK_OFF + line[at + len(segment):])


MARKS_LAG_MIN = 5   # столько минут без новых отметок в tasks.md при идущей работе — повод предупредить


def marks_lag(change_id: str, folder: Path, sp: dict) -> str:
    """Предупреждение, если исполнитель уже меняет файлы, а tasks.md в этой сессии давно не обновлялся."""
    started, tasks = LOGS / f"{change_id}.started", folder / "tasks.md"
    if not (sp["session_running"] and sp["acted"] and started.exists() and tasks.exists()):
        return ""
    last_mark = max(tasks.stat().st_mtime, float(started.read_text()))
    minutes = int((time.time() - last_mark) // 60)
    return f"⚠ отметки в tasks.md не обновлялись {minutes} мин" if minutes >= MARKS_LAG_MIN else ""


def card(change_id: str, width: int) -> list[str]:
    """Карточка change в работе. Мигает то, что работает сейчас: исполнитель, субагент или ревью,
    фоновая команда — каждое на своей строке, несколько сразу — все вместе."""
    folder = CHANGES / change_id
    done, total = task_counts(folder)
    sp = spending(change_id)
    inner = width - 4
    title = f" {change_id} "
    when = f" в работе {elapsed(change_id)} "
    top = "┌─" + title + "─" * max(1, width - 4 - len(title) - len(when)) + when + "─┐"
    pct = f"{100 * done // total}%" if total else "—"
    tail = f" {pct:>4}  {done}/{total}"
    cache = f" (из них чтение кэша {100 * sp['cache_read'] // sp['executor']}%)" if sp["executor"] else ""

    running_sub = sp["running"][-1] if sp["running"] else None
    reviewing = bool(running_sub) and "review" in (running_sub["type"] or "")
    if running_sub:
        effort = f" ({running_sub['effort']})" if running_sub.get("effort") else ""
        active_sub = (f"идёт ревью — {running_sub['type']}" if reviewing else f"идёт {running_sub['type']}") + effort
        subs = active_sub
    else:
        active_sub = ""
        subs = f"запусков {sp['finished']}" if sp["finished"] else "ещё не запускались"
    if sp["background"]:
        subs += f" · фоновых команд {sp['background']}"
    stage, next_stage = stage_now(change_id, folder, sp)
    queue_step = stage in QUEUE_STAGES or stage in ("Активация", "Коммит", "Синхронизация specs")
    session = f"{sp['model'] or '—'} · {sp['effort'] or '—'} · {sp['sessions']}-я"
    executor_busy = sp["session_running"] and not running_sub   # пока работает субагент, исполнитель ждёт его

    rows = [
        (bar(done, total, inner - len(tail) - 2) + tail, ""),
        (f"Этап:      {stage}" + ("" if stage in QUEUE_STAGES + ["Активация"] else " (по tasks.md)"),
         stage if reviewing or queue_step else ""),
        (f"Дальше:    {next_stage}", ""),
        (f"Сейчас:    {sp['last_action'] or '—'}", sp["last_action"] if executor_busy else ""),
        *([(f"Внимание:  {lag}", "")] if (lag := marks_lag(change_id, folder, sp)) else []),
        (f"Сессия:    {session}", ""),
        (f"Токены:    исполнитель {human(sp['executor'])}{cache} · субагенты {human(sp['subagents'])}", ""),
        (f"Субагенты: {subs}" + (f" · кругов ревью {review_rounds(folder)}" if review_rounds(folder) else ""), active_sub),
        (f"Стоимость: ${sp['cost']:.2f}" + (" (идущая сессия посчитается в конце)" if sp["sessions"] else ""), ""),
    ]
    for cmd in sp["background_running"]:
        active = f"▶ идёт: {cmd['description']}{since_text(cmd['since'])}"
        rows.append((f"Фон:       {active}", active))
    body = [f"│ {lit(fit(text, inner), segment)} │" for text, segment in rows]
    return [top] + body + ["└" + "─" * (width - 2) + "┘"]


def latest_error(change_id: str) -> dict | None:
    """Последний отчёт errors/ change: время, причина, неотмеченные задачи, ответ исполнителя."""
    reports = error_reports(change_id)
    return {**reports[0], "count": len(reports)} if reports else None


def boxed(title_left: str, title_right: str, rows: list[str], width: int) -> list[str]:
    """Рамка карточки; длинные строки переносятся внутри неё с отступом под подписью."""
    inner = width - 4
    top = "┌─" + title_left + "─" * max(1, width - 4 - len(title_left) - len(title_right)) + title_right + "─┐"
    body = []
    for row in rows:
        label = re.match(r"^(\S+:\s+)", row)
        indent = " " * (len(label.group(1)) if label else 0)
        for line in textwrap.wrap(row, inner, subsequent_indent=indent) or [""]:
            body.append(f"│ {fit(line, inner)} │")
    return [top] + body + ["└" + "─" * (width - 2) + "┘"]


def error_card(change_id: str, width: int) -> list[str]:
    """Карточка change, который не получился: что случилось, что осталось и что делать дальше."""
    folder = CHANGES / change_id
    done, total = task_counts(folder)
    err = latest_error(change_id)
    pct = f"{100 * done // total}%" if total else "—"
    tail = f" {pct:>4}  {done}/{total}"
    rows = [bar(done, total, width - 4 - len(tail) - 2) + tail]
    if err:
        rows.append(f"Когда:     {err['time']}" + (f" (неудач всего: {err['count']})" if err["count"] > 1 else ""))
        rows.append(f"Причина:   {err['reason']}")
        task_width = width - 4 - 11   # задача — одна строка под подписью «Осталось:»
        for i, task in enumerate(err["tasks"][:4]):
            rows.append(f"{'Осталось:' if i == 0 else '':<10} {fit(task, task_width).rstrip()}")
        if len(err["tasks"]) > 4:
            rows.append(f"{'':<10} … и ещё {len(err['tasks']) - 4}")
        if err["summary"]:
            rows.append(f"Исполнитель: {err['summary']}")
        if err["next_step"]:
            rows.append(f"Предлагает: {err['next_step']}")
        rows.append(f"Отчёт:     {err['path']}")
    else:
        rows.append("Отчёта в errors/ нет — смотри logs/" + change_id + ".log")
    rows.append(f"Повтор:    исправьте, затем queue_cli.py set {change_id} ready и закоммитьте meta.yaml")
    return boxed(f" ✖ {change_id} ", " не получился ", rows, width)


def blocked_card(width: int) -> list[str]:
    """Карточка «очередь не работает» из logs/queue.blocked: когда, почему и как исправить."""
    f = LOGS / "queue.blocked"
    if not f.exists():
        return []
    when, reason, fix = (f.read_text(encoding="utf-8").splitlines() + ["", "", ""])[:3]
    waiting = reason.startswith("Очередь ждёт")
    rows = [f"Когда:     {when}", f"Причина:   {reason}"]
    if fix:
        rows.append(f"Исправить: {fix}")
    rows.append("Дальше:    очередь продолжит сама после исправления" if waiting
                else "Дальше:    после исправления запустите очередь снова (make openspec_apply)")
    title = " ⏸ очередь ждёт " if waiting else " ⚠ очередь не запускается "
    return boxed(title, "", rows, width) + [""]


def approvals_card(width: int) -> list[str]:
    """Запросы подтверждения исполнителя, на которые автор ещё не ответил, — мигающей карточкой наверху."""
    folder = LOGS / "approvals"
    requests = [json.loads(r.read_text(encoding="utf-8")) for r in sorted(folder.glob("*.json"))
                if not r.with_suffix(".answer").exists()] if folder.exists() else []
    auto = (folder / "AUTO").exists()
    banner = ["⚡ подтверждения автоматически (кроме опасных) — выключить: make openspec_approve_manual", ""] if auto else []
    if not requests:
        return banner
    rows = []
    for r in requests:
        args = r["input"]
        what = short_path(str(args.get("file_path") or args.get("command") or args.get("skill") or args))
        rows.append(f"{r['id']}  {r['change']}: {r['tool_name']} {what}")
    rows.append("Ответ:     make openspec_approve — разрешить, make openspec_deny — отказать (ID=… для конкретного)")
    body = boxed(" ⏳ исполнитель ждёт подтверждения ", "", rows, width)
    return banner + [body[0]] + [lit(line, line[2:-2].rstrip()) if i < len(requests) else line
                                 for i, line in enumerate(body[1:-1])] + [body[-1], ""]


def progress_line(change_id: str, meta: dict, done_ids: set[str], width: int) -> str:
    """Одна строка change не в работе, обрезанная по ширине терминала."""
    folder = CHANGES / change_id
    done, total = task_counts(folder)
    pct = f"{100 * done // total:>3}%" if total else "   —"
    status = meta["status"]
    if status == "ready":
        waits = blockers(meta, done_ids)
        tail = (f"ждёт {', '.join(waits)}" if waits
                else "ready, но в папке незакоммиченные правки — закоммитьте, иначе очередь не возьмёт"
                if has_uncommitted(change_id)
                else "в очереди")
    else:
        tail = STATUS_RU.get(status, status)
        if has_uncommitted(change_id):
            tail += ", не закоммичен"
    return fit(f"{change_id[:30]:<30} {bar(done, total)} {pct} {done:>3}/{total:<3}  {tail}", width).rstrip()


def render_progress() -> str:
    width = min(shutil.get_terminal_size((100, 30)).columns, 110)
    done_ids = archived_ids()
    items = ordered_active()
    lines = [f"Очередь OpenSpec — {datetime.now():%H:%M:%S}", ""] + approvals_card(width) + blocked_card(width)
    for cid, m in items:
        if m["status"] == "in_progress" or (LOGS / f"{cid}.stage").exists():
            lines += card(cid, width) + [""]
        elif m["status"] == "failed":
            lines += error_card(cid, width) + [""]
        else:
            lines.append(progress_line(cid, m, done_ids, width))
    if not items:
        lines.append("Активных changes нет")
    return "\n".join(lines)


def cmd_progress(watch: bool) -> None:
    """Экран прогресса: данные перечитываются раз в 2 с, кадр — раз в 0,5 с, чтобы мигала идущая фоновая команда."""
    if not watch:
        print(show_frame(render_progress(), lit=False))
        return
    try:
        frame = 0
        while True:
            if frame % 4 == 0:
                screen = render_progress()
            # \033[H\033[J — курсор наверх и очистка экрана, как у docker pull
            sys.stdout.write("\033[H\033[J" + show_frame(screen, lit=frame % 2 == 0) + "\n\nCtrl+C — выход\n")
            sys.stdout.flush()
            frame += 1
            time.sleep(0.5)
    except KeyboardInterrupt:
        print()


# --- Отчёт для анализа -----------------------------------------------------

def cmd_report() -> None:
    print("\n".join(report_lines()))


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["progress"]:
            cmd_progress(watch=False)
        case ["progress", "--watch"]:
            cmd_progress(watch=True)
        case ["report"]:
            cmd_report()
        case ["record", cid, stream, model, effort]:
            cmd_record(cid, stream, model, effort)
        case ["finish", cid, outcome]:
            cmd_finish(cid, outcome)
        case _:
            sys.exit(__doc__)
