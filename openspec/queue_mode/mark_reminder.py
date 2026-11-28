"""Хук PostToolUse исполнителя очереди: напоминает отметить задачу в tasks.md.

Исполнитель обязан отмечать `[x]` каждую задачу сразу после её проверки, но может уйти
вперёд и править файлы нескольких задач подряд — тогда make openspec_tui часами
показывает 0 новых задач. Хук считает файлы вне openspec/changes/, изменённые после
последней правки tasks.md; с LIMIT и больше возвращает исполнителю напоминание.

run-queue.sh подключает его через --settings и передаёт имя change в OPENSPEC_CHANGE;
без этой переменной (обычная сессия) хук ничего не делает.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

LIMIT = 10
# Свои артефакты change, журналы и временные файлы — не код задачи
SKIP_PREFIXES = ("openspec/changes/", "logs/", "tmp/")


def changed_since_tasks(root: Path, tasks: Path) -> list[str]:
    """Файлы из git status вне SKIP_PREFIXES, изменённые позже tasks.md."""
    since = tasks.stat().st_mtime
    out = subprocess.run(
        ["git", "status", "--porcelain", "-uall"],
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout
    files = []
    for line in out.splitlines():
        path = line[3:].split(" -> ")[-1].strip('"')
        if path.startswith(SKIP_PREFIXES):
            continue
        full = root / path
        # Удалённый файл времени правки не имеет — его не считаем
        if full.is_file() and full.stat().st_mtime > since:
            files.append(path)
    return files


def reminder(change: str, files: list[str]) -> str:
    return (
        f"Изменено {len(files)} файлов после последней отметки в "
        f"openspec/changes/{change}/tasks.md, а новых [x] нет. Работай строго по одной задаче: "
        "код задачи → её «Проверка» → отметка [x] → следующая. Если задачи, к которым относятся "
        "эти правки, уже выполнены, прямо сейчас выполни их проверки (сузь аудит до блоков задачи) "
        "и отметь их. Если это одна большая задача — допиши её и отметь, не начиная следующую."
    )


def main() -> int:
    change = os.environ.get("OPENSPEC_CHANGE")
    if not change:
        return 0
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    tasks = root / "openspec" / "changes" / change / "tasks.md"
    if not tasks.is_file() or "- [ ]" not in tasks.read_text(encoding="utf-8"):
        return 0
    try:
        files = changed_since_tasks(root, tasks)
    except (OSError, subprocess.CalledProcessError):
        return 0
    if len(files) >= LIMIT:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": reminder(change, files),
            }
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
