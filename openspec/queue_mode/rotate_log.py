#!/usr/bin/env python3
"""Пишет строки из stdin в лог с ротацией: файл до 1 МБ, всего не больше 20 файлов.

  run-queue.sh --watch 2>&1 | ./venv/bin/python openspec/queue_mode/rotate_log.py logs/queue.log

Старые части: queue.log.1 (новее) … queue.log.19 (старше), дальше удаляются.
"""
import logging
import sys
from logging.handlers import RotatingFileHandler

MAX_BYTES = 1024 * 1024
FILES_TOTAL = 20


def open_log(path: str) -> logging.Logger:
    handler = RotatingFileHandler(
        path, maxBytes=MAX_BYTES, backupCount=FILES_TOTAL - 1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    log = logging.getLogger("queue")
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    return log


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    log = open_log(sys.argv[1])
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")  # битый байт не роняет лог
    # readline, а не for line in stdin: строка попадает в лог сразу, без буфера чтения
    for line in iter(sys.stdin.readline, ""):
        log.info(line.rstrip("\n"))
