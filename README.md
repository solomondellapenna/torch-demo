# Torch data acquisition and processing platform

Multi-source ingest, fusion, and human-in-the-loop promotion for the Torch.AI take-home.

**Hot-path split (no duplicated DAG):**

| Plane | Tool | Job |
|---|---|---|
| Collection | Vector | Files + OSINT HTTP → Kafka `raw` |
| Transport | Kafka | Inbox only (`raw`, `dead-letter`, `audit.ingest`) |
| Processing | Airflow + `fusion/` | normalize → validate → fuse → assign → Postgres |
| Record state / HITL | Postgres + Go API + React UI | quarantine / pending_review / promoted |
| Identity | Keycloak | JWT roles `analyst`, `reviewer`, `admin` |

Vector is the collection agent. It wraps source records in a shared envelope and stops there. Airflow is the only processing DAG. The review API is not a Kafka client and never calls the simulator.

Compose uses four networks: `collection` (simulator + Vector), `bus` (Kafka), `core` (Airflow, Postgres, API, Keycloak), `observe` (Prometheus, Grafana, Loki, plus scrape targets). The review API is not on `collection`, so it cannot reach the OSINT simulator. Vector is not on `core` and is not a Postgres client.

The assessment dataset is [testdata/source_a.json](testdata/source_a.json), [testdata/source_b.csv](testdata/source_b.csv), and [simulator/data.json](simulator/data.json) (served as `GET /external/events`).

## Prerequisites

- Docker Engine with Compose v2
- `curl` and `python3` (for the token / promote scripts)
- Python 3.11+ and Go 1.24+ only if you run unit tests on the host

## How to run

From the repository root:

```bash
docker compose up -d --build
# equivalent: make up
```

First boot can take a few minutes while Airflow migrates and Keycloak imports the realm. Wait until Vector, Keycloak, and the Airflow webserver are healthy, then check the API:

```bash
docker compose ps
curl -sf http://localhost:8080/healthz && echo
curl -sf http://localhost:8081/health && echo
curl -sf http://localhost:8082/realms/torch >/dev/null && echo keycloak ok
```

The `api` and `airflow-scheduler` containers have no Compose healthcheck; `GET /healthz` is the API readiness check.

Published ports:

- Review UI and API: http://localhost:8080
- Airflow UI: http://localhost:8081 (admin / admin)
- Keycloak: http://localhost:8082 (admin / admin)
- Grafana: http://localhost:3000 (admin / admin)
- Prometheus: http://localhost:9090

## End-to-end against the dataset

1. Vector publishes Source A (JSON file), Source B (CSV file), and Source C (simulator `GET /external/events`) onto Kafka `raw` once it is up. Source C scrapes every 30s.

2. Airflow DAG `fusion_pipeline` runs every minute. After Vector is healthy, trigger it immediately from the Airflow UI or:

   ```bash
   docker compose exec airflow-webserver airflow dags trigger fusion_pipeline
   ```

   If `GET /events` is still empty, wait for Vector to finish the first scrape and trigger the DAG again.

3. Query promoted events (next section). Internally corroborated rows are auto-promoted. OSINT-only rows, including foxtrot, stay in `pending_review` until a reviewer promotes them (fail-closed HITL).

## Query promoted events

`GET /events` returns a JSON array of **promoted** records only. Every review route except `/healthz` and `/metrics` needs a Keycloak bearer token.

```bash
TOKEN=$(./scripts/token.sh analyst)
curl -sS -H "Authorization: Bearer $TOKEN" http://localhost:8080/events | python3 -m json.tool
```

Demo users (password `{username}-pass`): `analyst`, `reviewer`, `admin`.

After fusion, before human review, the promoted set is the internally corroborated records:

| Logical event | Sources | Notes |
|---|---|---|
| alpha / movement / A / `2026-01-01T10:00:00Z` | A `1` + B `5` | B `5` EST normalized to UTC, then merged |
| bravo / signal / B / `10:05Z` | A `2` | |
| delta / movement / D / `10:30Z` | A `3` | |
| alpha / alert / A / `10:10Z` | B `3` | |
| charlie / movement / C / `10:12Z` | B `4` + C `8` | C free text becomes `description` |
| echo / alert / E / `10:25Z` | B `7` | |

X1, X2, and B `6` are quarantined and must not appear. C `5` (alpha + bravo fan-out), C `6`, and C `7` (foxtrot, `confidence` 0.42) are `pending_review`, so they are absent from `GET /events` until promoted.

Same token, one entity:

```bash
curl -sS -H "Authorization: Bearer $TOKEN" http://localhost:8080/entities/alpha | python3 -m json.tool
```

## Human review (OSINT / foxtrot)

Assessment grading expects foxtrot extracted **and promoted**. Default policy leaves OSINT-only / low-confidence rows in `pending_review`.

**UI:** open http://localhost:8080, sign in as `reviewer` / `reviewer-pass`, and use **Pending** to promote C `5`, C `6`, and C `7` (foxtrot). `analyst` / `analyst-pass` only sees **Promoted**. `admin` / `admin-pass` also sees **Quarantined** and **Workflow**.

**Headless:**

```bash
./scripts/promote-osint.sh
TOKEN=$(./scripts/token.sh analyst)
curl -sS -H "Authorization: Bearer $TOKEN" http://localhost:8080/events | python3 -m json.tool
curl -sS -H "Authorization: Bearer $TOKEN" http://localhost:8080/entities/foxtrot | python3 -m json.tool
```

After that, `GET /events` also includes the C `5` fan-out, C `6`, and foxtrot. Quarantined rows still do not appear.

For graders who want foxtrot promoted without a click, set `DEMO_AUTOPROMOTE: "true"` under `x-airflow-env` in `docker-compose.yml`, recreate the Airflow containers, and re-trigger `fusion_pipeline`. That auto-promotes every valid row; it does not un-quarantine X1, X2, or B `6`. Default is fail-closed HITL.

## Idempotent re-run

```bash
docker compose exec airflow-webserver airflow dags trigger replay_dataset
```

Event ids are deterministic. An already-`promoted` row is not demoted. Human-promoted rows stay promoted.

## API

All routes except `/healthz` and `/metrics` require `Authorization: Bearer <jwt>`.

| Method | Path | Roles |
|---|---|---|
| GET | `/events` | analyst, reviewer, admin (promoted only) |
| GET | `/events/{id}` | same; 404 if the caller cannot see that status |
| GET | `/entities/{entity}` | same, promoted only |
| GET | `/events/pending-review` | reviewer, admin |
| GET | `/events/quarantined` | admin |
| POST | `/events/{id}/promote` | reviewer, admin |
| GET | `/workflow/status` | admin |
| GET | `/healthz` | public |
| GET | `/metrics` | public (Prometheus) |

There is no `POST /events` on this process. Ingest is collection-plane only. Analysts who call `/events/pending-review` get 403; asking for a pending id on `/events/{id}` gets 404 so the record’s existence is not leaked.

## Tests

```bash
make test
```

Fusion tests cover the planted adversarial cases without Docker (`cd fusion && PYTHONPATH=. python3 -m unittest discover -s tests -v`). API tests cover reviewer promote vs analyst 403 on pending-review and 404 on a pending id.

Example fusion output (library run, HITL not applied) is in [output/promoted.json](output/promoted.json). That file has `promoted`, `pending_review`, and `quarantined` buckets — not the JSON array returned by `GET /events`.

## Layout

Review UI source is in `web/` (Vite + React). Compose builds it into the API image; `GET /` is the console, `/events` remains the JSON API.

See [design-memo.md](design-memo.md) for architecture, Source D, retries, and production notes.
