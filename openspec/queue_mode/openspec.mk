# Локальные команды очереди OpenSpec. Подключается из корневого Makefile (-include),
# запускается из корня репозитория. Серверу они не нужны: там нет venv и claude.

.PHONY: openspec_local_only openspec_apply openspec_apply_background openspec_apply_stop openspec_progress openspec_stats openspec_approve openspec_deny openspec_approve_all openspec_approve_manual openspec_auto_approve_param openspec_tui

# Защита от запуска на сервере: очереди нужны venv проекта и claude на рабочей машине
openspec_local_only:
	@[ -x venv/bin/python ] || { echo "Очередь OpenSpec запускается только локально: нет ./venv/bin/python"; exit 1; }

# Очередь OpenSpec: по одному доводит changes со статусом ready в meta.yaml (локально, не на сервере)
# AUTO_APPROVE=1 у openspec_apply и openspec_apply_background включает автоподтверждение перед стартом
openspec_auto_approve_param:
	@if [ "$(AUTO_APPROVE)" = 1 ]; then ./venv/bin/python openspec/queue_mode/approvals.py auto on; fi

openspec_apply: openspec_local_only openspec_auto_approve_param
	openspec/queue_mode/run-queue.sh

# Очередь OpenSpec в фоне: работает постоянно, новые ready-changes проверяет раз в 30 с.
# Вывод — logs/queue.log с ротацией: до 1 МБ, не больше 20 файлов (смотреть: tail -F logs/queue.log).
# Остановка — make openspec_apply_stop
openspec_apply_background: openspec_local_only openspec_auto_approve_param
	@mkdir -p logs
	@nohup sh -c 'openspec/queue_mode/run-queue.sh --watch 2>&1 | ./venv/bin/python openspec/queue_mode/rotate_log.py logs/queue.log' >/dev/null 2>&1 &
	@sleep 1; if [ -f logs/.queue.lock/pid ]; then \
		echo "Очередь запущена в фоне, PID $$(cat logs/.queue.lock/pid). Вывод: tail -F logs/queue.log"; \
	elif [ -f logs/queue.blocked ]; then echo "Очередь не запустилась:"; sed -n '2,3p' logs/queue.blocked; \
	else echo "Очередь не запустилась, смотри logs/queue.log:"; tail -5 logs/queue.log 2>/dev/null; fi

# Прерванный change возвращается в ready; сессия claude останавливается вместе с очередью
openspec_apply_stop: openspec_local_only
	@if [ -f logs/.queue.lock/pid ]; then \
		pid=$$(cat logs/.queue.lock/pid); pkill -TERM -P $$pid; kill -TERM $$pid && echo "Очередь (PID $$pid) остановлена"; \
	else echo "Очередь не запущена"; fi

# Прогресс очереди как у docker pull: полосы по tasks.md, этап, круг ревью, токены, время
openspec_progress: openspec_local_only
	@./venv/bin/python openspec/queue_mode/stats.py progress --watch

# Интерфейс очереди в терминале: слева очередь, changes и архив, справа документы выбранного change.
# Нужен Textual: ./venv/bin/pip install -r openspec/queue_mode/requirements.txt; выход — q
openspec_tui: openspec_local_only
	@./venv/bin/python openspec/queue_mode/tui.py

# Расход по changes для анализа: токены исполнителя и субагентов, круги ревью, время, стоимость
openspec_stats: openspec_local_only
	@./venv/bin/python openspec/queue_mode/stats.py report

# Запросы подтверждения исполнителя (правка в .claude/, неразрешённая команда): видны в make openspec_progress.
# Без ID — самый старый запрос; список — ./venv/bin/python openspec/queue_mode/approvals.py list
openspec_approve: openspec_local_only
	@./venv/bin/python openspec/queue_mode/approvals.py allow $(ID)

openspec_deny: openspec_local_only
	@./venv/bin/python openspec/queue_mode/approvals.py deny $(ID)

# Автоподтверждение: разрешать исполнителю всё сразу, кроме опасного (git push, reset --hard, смена ветки,
# sudo, rm -rf вне проекта, настройки .claude) — оно всё равно ждёт make openspec_approve.
# Переключается на ходу, без перезапуска очереди; решения — ./venv/bin/python openspec/queue_mode/approvals.py history
openspec_approve_all: openspec_local_only
	@./venv/bin/python openspec/queue_mode/approvals.py auto on

openspec_approve_manual: openspec_local_only
	@./venv/bin/python openspec/queue_mode/approvals.py auto off
