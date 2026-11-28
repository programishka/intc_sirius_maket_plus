#!/usr/bin/env python3
"""Очередь OpenSpec changes.

Запускать из корня репозитория через venv проекта (нужен PyYAML):
  ./venv/bin/python openspec/queue_mode/queue_cli.py <команда>

  queue_cli.py next           — напечатать id следующего change, готового к работе
  queue_cli.py set <id> <st>   — выставить статус (draft | ready | in_progress | failed | postponed | cancelled)
  queue_cli.py list            — показать очередь
  queue_cli.py group <id>      — напечатать group change (пусто, если его нет)

В работу берутся только changes со статусом ready. postponed — отложен на потом,
cancelled — отменён; оба в работу не берутся и в списке стоят в конце.
"""
import sys

# Без __pycache__: иначе он появляется в рабочем дереве.
sys.dont_write_bytecode = True

from openspec_state import (  # noqa: E402
    CHANGES, STATUSES, active, archived_ids, archived_metas, blockers, group_positions, has_uncommitted, next_ready,
    read_meta, write_meta_field,
)

PARKED = {"postponed", "cancelled"}  # не в работе и не скоро — в конец списка


def cmd_next() -> None:
    if change_id := next_ready():
        print(change_id)


def cmd_set(change_id: str, status: str) -> None:
    if status not in STATUSES:
        sys.exit(f"Неизвестный статус '{status}'. Допустимые: {', '.join(sorted(STATUSES))}")
    if not (CHANGES / change_id).exists():
        sys.exit(f"Change '{change_id}' не найден в {CHANGES}")
    # Только файл, без коммита: коммит статуса делает клавиша интерфейса или сама очередь
    write_meta_field(change_id, "status", status)


def cmd_list() -> None:
    done = archived_ids()
    items = sorted(active(), key=lambda x: (x[1]["status"] in PARKED, x[1]["priority"], x[0]))
    cancelled = {cid for cid, m in items if m["status"] == "cancelled"}
    if not items:
        print("Активных changes нет")
        return
    groups = group_positions({**archived_metas(), **dict(items)})
    print(f"{'приор.':>6}  {'change':<32} {'группа':<20} статус")
    for cid, m in items:
        b = blockers(m, done)
        extra = f"  (ждёт: {', '.join(b)})" if b else ""
        if dead := [dep for dep in b if dep in cancelled]:
            extra += f"  ⚠ зависит от отменённого: {', '.join(dead)}"
        if has_uncommitted(cid):
            extra += "  (не закоммичен — очередь не возьмёт)"
        if m["group"] and not cid.startswith(f"{m['group']}-"):
            extra += f"  ⚠ имя не начинается с группы {m['group']}-"
        print(f"{m['priority']:>6}  {cid:<32} {groups.get(cid, '—'):<20} {m['status']}{extra}")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["next"]:
            cmd_next()
        case ["set", cid, st]:
            cmd_set(cid, st)
        case ["list"]:
            cmd_list()
        case ["group", cid]:
            print(read_meta(cid)["group"] or "")
        case _:
            sys.exit(__doc__)