# Проектные настройки очереди OpenSpec для programishka_site (подключается из run-queue.sh).
# В другом проекте — свой project.sh или никакого: тогда проверки — pytest, без браузера.

# Исполнитель смотрит страницы глазами по skill ui-designer — без Playwright с Chromium работы нет.
NEED_PLAYWRIGHT=1

ALLOWED_TOOLS+=("Bash(.claude/skills/ui-designer/scripts/restart_dev.sh:*)")

PROJECT_PROMPT="Проверки в браузере делай сам по skill ui-designer: прод-сборка frontend на порту 3100
(npm run build, npx next start -p 3100), Django — ./venv/bin/python manage.py runserver 127.0.0.1:8000,
аудит — .claude/skills/ui-designer/scripts/audit_page.py. Серверы запускай в фоне и останавливай после проверки.
Если автор уже запустил next dev или Django — не запускай npm run build (он портит общую .next
у работающего dev) и не останавливай чужие процессы: проверяй на его серверах (3000, 8000).
Сборку frontend, пока работает next dev автора, делай в копии: rsync frontend в tmp/, node_modules — ссылкой (ln -s).
Для проверок под входом заведи временного локального суперпользователя и удали его после проверки.
В frontend — через cd frontend && ... или npm --prefix frontend.
Python с Playwright — $PLAYWRIGHT_PY, например: $PLAYWRIGHT_PY .claude/skills/ui-designer/scripts/audit_page.py ..."

# Проверки проекта после сессии исполнителя: тесты Django и тесты frontend.
project_checks_pass() {
  ./venv/bin/pytest -q \
    && find frontend/src -name '*.test.mjs' -not -path '*/node_modules/*' -print0 \
       | xargs -0 node --test
}
