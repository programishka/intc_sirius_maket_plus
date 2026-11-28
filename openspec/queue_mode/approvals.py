#!/usr/bin/env python3
"""Ответы автора на запросы подтверждения исполнителя очереди OpenSpec.

Запускать из корня репозитория:
  ./venv/bin/python openspec/queue_mode/approvals.py list            — ждущие запросы
  ./venv/bin/python openspec/queue_mode/approvals.py allow [<id>]    — разрешить (без id — самый старый)
  ./venv/bin/python openspec/queue_mode/approvals.py deny [<id>]     — отказать (без id — самый старый)
  ./venv/bin/python openspec/queue_mode/approvals.py auto on|off     — автоподтверждение (опасное всё равно спрашивается)
  ./venv/bin/python openspec/queue_mode/approvals.py history         — последние решения

Те же ответы даёт интерфейс очереди (tui.py). Каждый ответ автора пишется ещё и в историю
change — openspec/changes/<change>/approvals.log (в .gitignore).
"""
import json
import sys
from datetime import datetime
from pathlib import Path

from approvals_mcp import TIMEOUT

APPROVALS = Path("logs/approvals")
AUTO_FLAG = APPROVALS / "AUTO"
HISTORY = APPROVALS / "history.log"
CHANGES = Path("openspec/changes")
CHANGE_HISTORY = "approvals.log"
VERDICT_RU = {"allow": "разрешено", "deny": "отказано"}


def set_auto(on: bool) -> str:
    APPROVALS.mkdir(parents=True, exist_ok=True)
    if on:
        AUTO_FLAG.touch()
        return ("Автоподтверждение включено: исполнитель получает разрешения сразу, кроме опасных "
                "(git push, reset --hard, смена ветки, sudo, rm -rf вне проекта, настройки .claude). "
                "Выключить: make openspec_approve_manual")
    AUTO_FLAG.unlink(missing_ok=True)
    return "Автоподтверждение выключено: каждое действие вне разрешённых ждёт make openspec_approve"


def is_auto() -> bool:
    return AUTO_FLAG.exists()


def pending() -> list[dict]:
    """Запросы без ответа, старые первыми. Запрос, который исполнитель ещё пишет или уже убрал, пропускается."""
    waiting = []
    for r in sorted(APPROVALS.glob("*.json")) if APPROVALS.exists() else []:
        try:
            if not r.with_suffix(".answer").exists():
                waiting.append(json.loads(r.read_text(encoding="utf-8")))
        except (FileNotFoundError, json.JSONDecodeError):
            continue
    return waiting


def requested(request: dict) -> str:
    """Что просит исполнитель — файл, команда или skill целиком."""
    args = request["input"]
    return str(args.get("file_path") or args.get("command") or args.get("skill") or json.dumps(args, ensure_ascii=False))


def summary(request: dict) -> str:
    """Что просит исполнитель — одной строкой."""
    return f"{request['tool_name']}: {requested(request)[:160]}"


def waiting_times(request: dict, now: datetime | None = None) -> tuple[int, int]:
    """Сколько секунд запрос ждёт и сколько осталось до отказа по таймауту."""
    waited = int(((now or datetime.now()) - datetime.fromisoformat(request["created"])).total_seconds())
    return waited, max(0, TIMEOUT - waited)


def reply(verdict: str, request_id: str | None) -> str:
    """Ответить на запрос (без id — на самый старый) и записать ответ в историю change."""
    waiting = pending()
    if not waiting:
        raise LookupError("Запросов подтверждения нет")
    chosen = next((r for r in waiting if r["id"] == request_id), None) if request_id else waiting[0]
    if not chosen:
        raise LookupError(f"Нет ждущего запроса {request_id}")
    (APPROVALS / f"{chosen['id']}.answer").write_text(verdict, encoding="utf-8")
    remember_in_change(chosen, verdict)
    return f"{'Разрешено' if verdict == 'allow' else 'Отказано'}: {chosen['change']} — {summary(chosen)}"


def remember_in_change(request: dict, verdict: str) -> None:
    """Строка в историю ответов change: когда, что решено и о чём."""
    folder = CHANGES / request["change"]
    if not request["change"] or not folder.is_dir():
        return
    with open(folder / CHANGE_HISTORY, "a", encoding="utf-8") as log:
        log.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {VERDICT_RU[verdict]}  "
                  f"{request['tool_name']}: {requested(request)}\n")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["list"]:
            for r in pending():
                print(f"{r['id']}  {r['created']}  {r['change']}  {summary(r)}")
        case ["auto", "on" | "off" as mode]:
            print(set_auto(mode == "on"))
        case ["history"]:
            print("\n".join(HISTORY.read_text(encoding="utf-8").splitlines()[-30:]) if HISTORY.exists()
                  else "Решений ещё не было")
        case ["allow" | "deny" as verdict, *rest]:
            try:
                print(reply(verdict, rest[0] if rest else None))
            except LookupError as error:
                sys.exit(str(error))
        case _:
            sys.exit(__doc__)
