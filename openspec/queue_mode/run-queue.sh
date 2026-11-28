#!/usr/bin/env bash
# Берёт готовые changes по очереди и доводит каждый в новой сессии Claude Code
# по skill openspec-autopilot. Круги ревью 1–2 исполнитель ведёт на EFFORT; если после
# 2-го круга остались критичные замечания, круги 3–4 ведёт новая сессия на EFFORT_HARD.
# При первой неудаче очередь останавливается.
#
# Запуск из любой папки репозитория:
#   openspec/queue_mode/run-queue.sh                — разобрать готовые changes и выйти
#   openspec/queue_mode/run-queue.sh --watch [сек]  — работать постоянно: когда готовых нет
#                                                или дерево не чистое, проверять раз в 30 с
# Длинную очередь удобнее запускать в tmux, чтобы она не зависела от окна терминала.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

PY=./venv/bin/python
QUEUE="$PY openspec/queue_mode/queue_cli.py"
STATS="$PY openspec/queue_mode/stats.py"   # прогресс и расход: stats.json change, make openspec_progress
SESSION=0
CH=""
LOCK=logs/.queue.lock   # одна очередь на репозиторий

WATCH=0
INTERVAL=30
case "${1:-}" in
  --watch) WATCH=1; INTERVAL="${2:-$INTERVAL}" ;;
  "") ;;
  *) echo "Использование: $0 [--watch [секунды]]"; exit 2 ;;
esac

# Модель и уровень рассуждений исполнителя. Ревьюер задан отдельно:
# .claude/agents/openspec-reviewer.md (model, effort).
MODEL=claude-opus-5-5
EFFORT=medium
EFFORT_HARD=high
HANDOFF="## Передано на $EFFORT_HARD после 2 кругов"   # метка в review.md

# Python с Playwright для проверок в браузере (skill ui-designer) — venv проекта,
# Playwright ставится из requirements-dev.txt. Путь полный, чтобы не зависеть от PATH.
PLAYWRIGHT_PY="${PLAYWRIGHT_PY:-$PY}"

# Что исполнитель запускает без подтверждения (в -p подтвердить некому — остальное отклоняется).
# CLI проверяет каждую часть цепочки (&&, ;, |, for) отдельно, поэтому нужны и мелкие утилиты.
ALLOWED_TOOLS=(
  "Skill" "Agent"
  "Bash(openspec:*)"
  "Bash(./venv/bin/pytest:*)" "Bash(./venv/bin/python:*)"
  "Bash(python3:*)" "Bash(python3.14:*)" "Bash($PLAYWRIGHT_PY:*)"
  "Bash(node:*)" "Bash(npm:*)" "Bash(npx:*)"
  "Bash(git status:*)" "Bash(git diff:*)" "Bash(git log:*)" "Bash(git show:*)"
  "Bash(git add:*)" "Bash(git commit:*)" "Bash(git check-ignore:*)" "Bash(git rev-parse:*)"
  "Bash(ls:*)" "Bash(cat:*)" "Bash(find:*)" "Bash(grep:*)" "Bash(cd:*)" "Bash(sleep:*)"
  "Bash(head:*)" "Bash(tail:*)" "Bash(echo:*)" "Bash(printf:*)" "Bash(wc:*)" "Bash(sort:*)"
  "Bash(uniq:*)" "Bash(cut:*)" "Bash(tr:*)" "Bash(awk:*)" "Bash(sed:*)" "Bash(xargs:*)"
  "Bash(diff:*)" "Bash(stat:*)" "Bash(date:*)" "Bash(which:*)" "Bash(test:*)" "Bash(true)"
  "Bash(mkdir:*)" "Bash(touch:*)" "Bash(rsync:*)" "Bash(ln:*)"
  "Bash(curl:*)" "Bash(lsof:*)" "Bash(kill:*)" "Bash(pkill:*)"
)

# Проектные настройки очереди — openspec/queue_mode/project.sh. У каждого проекта свой, файл необязателен:
#   NEED_PLAYWRIGHT=1       — без Playwright с Chromium у PLAYWRIGHT_PY очередь не стартует;
#   PROJECT_PROMPT="…"      — правила исполнителю под проект (браузер, серверы, сборка);
#   ALLOWED_TOOLS+=(…)      — дополнительные команды без подтверждения;
#   project_checks_pass()   — проверки проекта после сессии исполнителя.
NEED_PLAYWRIGHT=0
PROJECT_PROMPT=""

# По умолчанию — pytest из venv, если он есть; «тестов не найдено» (код 5) — не ошибка.
project_checks_pass() {
  "$PY" -c 'import pytest' 2>/dev/null || return 0
  local rc=0
  "$PY" -m pytest -q || rc=$?
  [ "$rc" = 0 ] || [ "$rc" = 5 ]
}

if [ -f openspec/queue_mode/project.sh ]; then
  . openspec/queue_mode/project.sh
fi

# claude из PATH, иначе — из самого нового расширения VS Code.
CLAUDE="$(command -v claude || ls -d "$HOME"/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude 2>/dev/null | sort -V | tail -1 || true)"

# Почему очередь не работает — для make openspec_progress (карточка наверху экрана).
# Файл удаляется, как только помеха исчезла.
BLOCKED=logs/queue.blocked

# Очередь не может работать: причина и как исправить — на экран и в BLOCKED.
note_blocked() {
  mkdir -p logs
  { date '+%Y-%m-%d %H:%M:%S'; echo "$1"; echo "$2"; } > "$BLOCKED"
}

stop_blocked() {
  note_blocked "$1" "$2"
  echo "$1"
  [ -z "$2" ] || echo "  $2"
  exit 1
}

# Проверки окружения до начала работы.
[ -x "$PY" ] || { echo "Нет $PY — создайте venv проекта"; exit 1; }
"$PY" -c 'import yaml' 2>/dev/null || stop_blocked "Нет PyYAML у $PY — очередь читает meta.yaml через него. Поставьте:" \
  "$PY -m pip install -r requirements-dev.txt"
[ -x "$CLAUDE" ] || stop_blocked "claude не найден ни в PATH, ни в расширении VS Code" \
  "установите Claude Code (CLI или расширение VS Code) и запустите очередь снова"
# Без Playwright и Chromium исполнитель не закроет задачи проверки глазами — лучше упасть сразу.
if [ "$NEED_PLAYWRIGHT" = 1 ] && ! "$PLAYWRIGHT_PY" -c 'import os, sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    sys.exit(0 if os.path.exists(p.chromium.executable_path) else 1)' 2>/dev/null; then
  stop_blocked "Нет Playwright с Chromium у $PLAYWRIGHT_PY — без него исполнитель не проверит страницы в браузере. Поставьте:" \
    "$PLAYWRIGHT_PY -m pip install -r requirements-dev.txt && $PLAYWRIGHT_PY -m playwright install chromium"
fi

# Незакоммиченные правки, мешающие очереди. Черновики других changes в
# openspec/changes/<id>/ не мешают: автор пишет их параллельно, в коммиты очереди
# они не попадают. Архив и всё остальное — мешают.
blocking_changes() {
  git -c core.quotePath=false status --porcelain \
    | awk '{ path = substr($0, 4) }
           path ~ /^openspec\/changes\/[^\/]+\// && path !~ /^openspec\/changes\/archive\// { next }
           { print }'
}

tree_is_clean() {
  [ -z "$(blocking_changes)" ]
}

# Блокировка — первой: при работающей очереди дерево обычно не чистое,
# и человек должен увидеть «очередь уже работает», а не «дерево не чистое».
mkdir -p logs
# Блокировка от упавшего или перезагруженного запуска: процесса уже нет — убираем.
if [ -f "$LOCK/pid" ] && ! kill -0 "$(cat "$LOCK/pid")" 2>/dev/null; then
  rm -rf "$LOCK"
fi
if ! mkdir "$LOCK" 2>/dev/null; then
  if [ "$(cat "$LOCK/mode" 2>/dev/null)" = watch ]; then
    echo "Очередь уже работает в фоне (PID $(cat "$LOCK/pid" 2>/dev/null)) — второй запуск не нужен."
    echo "Вывод: tail -F logs/queue.log, остановка: make openspec_apply_stop"
  else
    echo "Очередь уже выполняется (PID $(cat "$LOCK/pid" 2>/dev/null)) — дождитесь окончания."
  fi
  exit 1
fi
echo $$ > "$LOCK/pid"   # по нему make openspec_apply_stop останавливает очередь
[ "$WATCH" = 1 ] && echo watch > "$LOCK/mode" || echo once > "$LOCK/mode"
trap 'rm -rf "$LOCK"' EXIT

if [ "$WATCH" = 0 ] && ! tree_is_clean; then
  stop_blocked "Есть незакоммиченные правки вне черновиков changes — закоммитьте или уберите их:" \
    "$(blocking_changes | cut -c4- | paste -sd ' ' -)"
fi
rm -f "$BLOCKED"   # все проверки пройдены

# Прерванный change (Ctrl+C) возвращается в ready, чтобы не застрять в in_progress.
on_interrupt() {
  if [ -n "$CH" ]; then
    $QUEUE set "$CH" ready
    rm -f "logs/$CH.stage"   # иначе прогресс показывал бы прерванную сессию как идущую
    echo "⏸  Прервано: $CH возвращён в ready, его правки остались в рабочем дереве."
    echo "   Пока они не закоммичены (например, отметки в tasks.md), очередь этот change не возьмёт."
  fi
  exit 130
}
trap on_interrupt INT TERM

# Change доведён, если исполнитель отметил все задачи и проверки проекта прошли.
# При неудаче причина — в FAIL_REASON, вывод проверок — в logs/<change>.checks.log.
FAIL_REASON=""
change_succeeded() {
  local rc=0
  implement_change || rc=$?
  if ! all_tasks_done "$CH"; then
    FAIL_REASON="исполнитель остановился: в tasks.md остались неотмеченные задачи"
    return 1
  fi
  if [ "$rc" != 0 ]; then
    FAIL_REASON="сессия исполнителя завершилась с ошибкой (код $rc)"
    return 1
  fi
  set_stage "Проверки проекта"
  if ! project_checks_pass > "logs/$CH.checks.log" 2>&1; then
    FAIL_REASON="не прошли проверки проекта (pytest, node --test)"
    return 1
  fi
}

# Отчёт о неудаче — openspec/changes/<change>/errors/<дата_время>.log (в .gitignore;
# папка удаляется перед архивацией). Печатает путь к отчёту.
write_error_report() {
  local dir="openspec/changes/$CH/errors" report
  mkdir -p "$dir"
  report="$dir/$(date '+%Y-%m-%d_%H-%M-%S').log"
  {
    echo "Change:  $CH"
    echo "Время:   $(date '+%Y-%m-%d %H:%M:%S')"
    echo "Причина: $FAIL_REASON"
    echo
    echo "Неотмеченные задачи:"
    grep -E -- '- \[ \]' "openspec/changes/$CH/tasks.md" 2>/dev/null || echo "  нет"
    if [[ "$FAIL_REASON" == *проверки* ]]; then
      echo
      echo "Проверки проекта, конец вывода:"
      tail -60 "logs/$CH.checks.log"
    fi
    echo
    echo "Сессии исполнителя — последний ответ каждой:"
    cat "logs/$CH.log"
  } > "$report"
  echo "$report"
}


all_tasks_done() {
  local tasks="openspec/changes/$1/tasks.md"
  [ -f "$tasks" ] && ! grep -q -- '- \[ \]' "$tasks"
}

# Этап очереди для make openspec_progress: logs/<change>.stage. «Исполнитель» значит, что
# этап берётся из потока сессии и tasks.md; остальные этапы — шаги самой очереди.
set_stage() {
  echo "$1" > "logs/$CH.stage"
}

# Сессия исполнителя: run_agent <effort> <prompt>. Лог дописывается в logs/<change>.log.
# Только настройки проекта и без MCP: глобальные правила и каталоги других проектов
# из ~/.claude/settings.json исполнителю не видны.
# Поток сессии — logs/<change>.<N>-<effort>.jsonl: по нему stats.py считает токены
# исполнителя и субагентов на лету, а после сессии пишет расход в stats.json change.
run_agent() {
  SESSION=$((SESSION + 1))
  local stream="logs/$CH.$SESSION-$1.jsonl" rc=0
  set_stage "Исполнитель"
  # Чего нет в ALLOWED_TOOLS (и правки в .claude/) — не отказ, а запрос автору через
  # approvals_mcp.py: make openspec_progress показывает его, ответ — make openspec_approve / openspec_deny.
  local approvals="{\"mcpServers\":{\"openspec-approvals\":{\"command\":\"$PY\",\"args\":[\"openspec/queue_mode/approvals_mcp.py\"],\"env\":{\"OPENSPEC_CHANGE\":\"$CH\"}}}}"
  # mark_reminder.py после каждой правки файла напоминает отметить задачу, если с последней
  # отметки в tasks.md изменено много файлов (исполнитель ушёл вперёд без [x]).
  local hooks="{\"hooks\":{\"PostToolUse\":[{\"matcher\":\"Edit|Write|MultiEdit|NotebookEdit\",\"hooks\":[{\"type\":\"command\",\"command\":\"$PY openspec/queue_mode/mark_reminder.py\"}]}]}}"
  OPENSPEC_CHANGE="$CH" MCP_TOOL_TIMEOUT=2000000 "$CLAUDE" -p "$2" \
    --settings "$hooks" \
    --model "$MODEL" \
    --effort "$1" \
    --output-format stream-json --verbose \
    --setting-sources project --strict-mcp-config \
    --mcp-config "$approvals" --permission-prompt-tool mcp__openspec-approvals__approve \
    --permission-mode acceptEdits \
    --allowedTools "${ALLOWED_TOOLS[@]}" \
    > "$stream" 2>> "logs/$CH.log" || rc=$?
  $STATS record "$CH" "$stream" "$MODEL" "$1"
  return $rc
}

handed_off() {
  grep -qF -- "$HANDOFF" "openspec/changes/$1/review.md" 2>/dev/null
}

# Круги 1–2: если исполнитель передал change дальше, круги 3–4 ведёт сессия на EFFORT_HARD.
implement_change() {
  local rules="Правила работы — в openspec/config.yaml и в задачах openspec/changes/$CH/tasks.md.
Не изменяй meta.yaml и другие changes. Не архивируй change.
Автор параллельно пишет другие changes в openspec/changes/: их папки не трогай, не исправляй
и не включай в коммиты; в коммит добавляй только свои файлы явными путями.
Задачи — строго по одной: код задачи → её «Проверка» → [x] в tasks.md → только потом следующая.
Не пиши код вперёд нескольких задач и не откладывай их проверки на общий прогон в конце.
Коммить по шагам skill: после реализации и после каждого круга ревью.
Sync specs не коммить — sync и архив закоммитит скрипт очереди.
Подтвердить команду в этой сессии некому — CLI сам отклоняет: циклы for с переменными,
cd .. и cd вместе с git в одной команде, git -C, скобки ( … ; … ), find -exec sh -c. Запускай команды по одной, git — без cd и -C (из корня репозитория).
Действия, которых нет в разрешённых (например, правка в .claude/), CLI отправит автору на подтверждение — дождись ответа.
$PROJECT_PROMPT
Если упёрся в блокер — остановись и опиши проблему в последнем сообщении."

  run_agent "$EFFORT" "Доведи OpenSpec change '$CH' до готовности по skill openspec-autopilot,
но проведи не более 2 кругов ревью. Если после 2-го круга остались критичные замечания —
не исправляй их: допиши в openspec/changes/$CH/review.md раздел '$HANDOFF'
со списком этих замечаний, задачи ревью оставь открытыми, sync не делай и остановись.
$rules" || return 1

  all_tasks_done "$CH" && return 0
  handed_off "$CH" || return 1

  echo "   После 2 кругов остались замечания — круги 3–4 ведёт сессия на $EFFORT_HARD"
  run_agent "$EFFORT_HARD" "Продолжи OpenSpec change '$CH' по skill openspec-autopilot с круга 3.
Apply, verify и круги 1–2 уже выполнены — не повторяй их; итоги в openspec/changes/$CH/review.md.
Исправь критичные замечания из раздела '$HANDOFF', затем проведи круги 3 и 4
по правилам skill (ревьюеру круга 3 передай дословно эти замечания). После 4-го круга —
как в skill: неисправленное в review.md, задачи ревью открыты.
$rules"
}

# Код и круги ревью закоммитил исполнитель; здесь — один коммит на sync specs и архив.
# Scope — group части изменения, иначе openspec. Group читается до архивации.
commit_archive() {
  local scope="${2:-openspec}"
  # Только этот change, его архив и основные specs — черновики других changes не попадают.
  git add -A -- "openspec/changes/$1" openspec/changes/archive/*-"$1" openspec/specs
  git commit -q -F - <<EOF
docs($scope): change $1 синхронизирован и заархивирован

Требования change перенесены в основные specs, папка change перемещена в архив.
EOF
}

# Пишет сообщение ожидания один раз, пока причина ожидания не сменится.
WAITING=""
wait_for() {
  if [ "$WAITING" != "$1" ]; then
    echo "$(date '+%H:%M:%S') ⏳ $1 — проверяю раз в $INTERVAL с (Ctrl+C — выход)"
    WAITING="$1"
  fi
  sleep "$INTERVAL"
}

echo "Исполнитель: $MODEL, effort $EFFORT, с 3-го круга ревью $EFFORT_HARD ($("$CLAUDE" --version))"
[ "$WATCH" = 1 ] && echo "Режим ожидания: новые ready-changes проверяются раз в $INTERVAL с"
echo "Очередь перед запуском:"
$QUEUE list
echo

while true; do
  if ! tree_is_clean; then
    if [ "$WATCH" = 0 ]; then
      stop_blocked "Остались незакоммиченные правки вне черновиков changes — очередь остановлена:" \
        "$(blocking_changes | cut -c4- | paste -sd ' ' -)"
    fi
    note_blocked "Очередь ждёт: незакоммиченные правки вне черновиков changes — закоммитьте или уберите их:" \
      "$(blocking_changes | cut -c4- | paste -sd ' ' -)"
    wait_for "Есть незакоммиченные правки вне черновиков changes, жду коммита"
    continue
  fi
  rm -f "$BLOCKED"
  CH="$($QUEUE next)"
  if [ -z "$CH" ]; then
    [ "$WATCH" = 1 ] || break
    wait_for "Готовых changes нет, жду новых"
    continue
  fi
  WAITING=""

  echo "$(date '+%H:%M:%S') === Берём в работу: $CH ==="
  $QUEUE set "$CH" in_progress
  set_stage "Активация"

  : > "logs/$CH.log"
  rm -f "logs/$CH".*.jsonl
  date +%s > "logs/$CH.started"
  SESSION=0
  if change_succeeded; then
    $QUEUE set "$CH" ready   # чтобы в архив ушёл не in_progress
    $STATS finish "$CH" archived   # stats.json переедет в архив на диске (в git его нет)
    group="$($QUEUE group "$CH")"
    rm -rf "openspec/changes/$CH/errors"   # отчёты прошлых неудач в архив не идут
    set_stage "Архивация"
    openspec archive "$CH" --yes
    set_stage "Коммит архива"
    commit_archive "$CH" "$group"
    rm -f "logs/$CH.stage"
    echo "✅ $CH готов: $(git log --oneline -1)"
    CH=""
  else
    $QUEUE set "$CH" failed
    $STATS finish "$CH" failed
    rm -f "logs/$CH.stage"
    report="$(write_error_report)"
    echo "❌ $CH не получился: $FAIL_REASON"
    echo "   Подробности: $report"
    echo "   Коммиты реализации и кругов ревью остались; незакоммиченное — в рабочем дереве. Очередь остановлена."
    echo "   Разберитесь, верните статус: $QUEUE set $CH ready — и запустите снова."
    exit 1
  fi
done

echo "Готовых к работе changes больше нет."   # сюда доходит только разовый запуск
$QUEUE list
