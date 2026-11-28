.PHONY: up build down

up:
	docker compose up --build -d --wait

build:
	docker compose build

down:
	docker compose down

-include openspec/queue_mode/openspec.mk
