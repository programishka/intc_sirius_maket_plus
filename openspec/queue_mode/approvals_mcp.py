#!/usr/bin/env python3
"""MCP-сервер подтверждений для исполнителя очереди OpenSpec (stdio, без внешних зависимостей).

Claude Code вызывает его инструмент `approve` через `--permission-prompt-tool`, когда исполнителю
нужно разрешение (например, правка в `.claude/`). Сервер пишет запрос в
logs/approvals/<id>.json и ждёт ответа автора в logs/approvals/<id>.answer (`allow` или `deny`),
который ставит `make openspec_approve` / `make openspec_deny`. Нет ответа за
OPENSPEC_APPROVAL_TIMEOUT секунд (по умолчанию 540) — отказ. Больше 10 минут ждать нельзя: CLI сам
обрывает подтверждение через 10 минут («Connection closed»), и ответ автора уже никто не прочитает.

Режим автоподтверждения (файл logs/approvals/AUTO, `make openspec_approve_all`) разрешает сразу,
кроме опасных действий из DANGEROUS — их автор подтверждает всегда. Каждое решение пишется
в logs/approvals/history.log.
"""
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

APPROVALS = Path("logs/approvals")
TIMEOUT = int(os.environ.get("OPENSPEC_APPROVAL_TIMEOUT", "540"))
AUTO_FLAG = APPROVALS / "AUTO"
HISTORY = APPROVALS / "history.log"

# Что автор подтверждает всегда, даже в режиме автоподтверждения: необратимое,
# выход за пределы проекта, смена ветки, права и настройки самого Claude Code.
DANGEROUS = [
    r"\bgit\s+push\b", r"\bgit\s+reset\s+--hard\b", r"\bgit\s+clean\b",
    r"\bgit\s+(checkout|switch)\b", r"\bsudo\b", r"--force\b",
    r"\brm\s+-\w*r\w*\s+(/|~|\.\.)", r"\.claude/settings[^/]*\.json",
]

TOOL = {
    "name": "approve",
    "description": "Спросить автора, разрешить ли исполнителю действие, требующее подтверждения.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "tool_name": {"type": "string"},
            "input": {"type": "object"},
            "tool_use_id": {"type": "string"},
        },
        "required": ["tool_name", "input"],
    },
}


def is_dangerous(tool_name: str, tool_input: dict) -> bool:
    text = json.dumps(tool_input, ensure_ascii=False)
    return any(re.search(pattern, text) for pattern in DANGEROUS)


def remember(verdict: str, tool_name: str, tool_input: dict) -> None:
    """Строка в историю решений: когда, какой change, что решено и о чём."""
    what = tool_input.get("file_path") or tool_input.get("command") or json.dumps(tool_input, ensure_ascii=False)
    with open(HISTORY, "a", encoding="utf-8") as log:
        log.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {os.environ.get('OPENSPEC_CHANGE', '')}  "
                  f"{verdict}  {tool_name}: {str(what)[:300]}\n")


def ask_author(tool_name: str, tool_input: dict) -> dict:
    """В режиме автоподтверждения — разрешить сразу (кроме опасного); иначе запрос в файл и ответ автора
    из файла рядом; без ответа до таймаута — отказ."""
    APPROVALS.mkdir(parents=True, exist_ok=True)
    if AUTO_FLAG.exists() and not is_dangerous(tool_name, tool_input):
        remember("авто", tool_name, tool_input)
        return {"behavior": "allow", "updatedInput": tool_input}
    request_id = datetime.now().strftime("%H%M%S-") + uuid.uuid4().hex[:4]
    request = APPROVALS / f"{request_id}.json"
    answer = APPROVALS / f"{request_id}.answer"
    request.write_text(json.dumps({
        "id": request_id,
        "change": os.environ.get("OPENSPEC_CHANGE", ""),
        "created": datetime.now().isoformat(timespec="seconds"),
        "tool_name": tool_name,
        "input": tool_input,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    deadline = time.time() + TIMEOUT
    while time.time() < deadline:
        if answer.exists():
            verdict = answer.read_text(encoding="utf-8").strip()
            request.unlink(missing_ok=True)
            answer.unlink(missing_ok=True)
            remember("разрешено" if verdict == "allow" else "отказано", tool_name, tool_input)
            if verdict == "allow":
                return {"behavior": "allow", "updatedInput": tool_input}
            return {"behavior": "deny", "message": "Автор отказал в подтверждении."}
        time.sleep(1)
    request.unlink(missing_ok=True)
    remember("таймаут", tool_name, tool_input)
    return {"behavior": "deny", "message": f"Автор не ответил за {TIMEOUT // 60} мин — отказ."}


def handle(message: dict) -> dict | None:
    method, params = message.get("method"), message.get("params") or {}
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion", "2024-11-05"),
                  "capabilities": {"tools": {}},
                  "serverInfo": {"name": "openspec-approvals", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [TOOL]}
    elif method == "tools/call":
        args = params.get("arguments") or {}
        verdict = ask_author(args.get("tool_name", ""), args.get("input") or {})
        result = {"content": [{"type": "text", "text": json.dumps(verdict, ensure_ascii=False)}]}
    elif method == "ping":
        result = {}
    elif "id" not in message:
        return None   # уведомление, ответ не нужен
    else:
        return {"jsonrpc": "2.0", "id": message["id"],
                "error": {"code": -32601, "message": f"нет метода {method}"}}
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


if __name__ == "__main__":
    for line in sys.stdin:
        if line.strip():
            reply = handle(json.loads(line))
            if reply is not None:
                sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                sys.stdout.flush()
