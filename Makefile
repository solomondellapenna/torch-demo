.PHONY: test up down logs token promote
test:
	cd fusion && PYTHONPATH=. python3 -m unittest discover -s tests -v
	cd api && go test ./...

up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f vector airflow-scheduler api

token:
	./scripts/token.sh $(USER)

promote:
	./scripts/promote-osint.sh
