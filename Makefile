.PHONY: up build down load_data

up:
	docker compose up --build -d --wait

build:
	docker compose build

down:
	docker compose down

load_data:
	@printf 'Путь к CSV: '; IFS= read -r file || test -n "$$file"; \
	if ! test -f "$$file" || ! test -r "$$file"; then \
		echo 'Укажите путь к доступному для чтения файлу CSV.' >&2; exit 1; \
	fi; \
	docker compose exec -T backend python manage.py import_events - < "$$file"

-include openspec/queue_mode/openspec.mk
