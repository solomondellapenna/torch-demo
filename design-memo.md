# Design Memo

## Overview
This is my quick take (and probably overkill) on designing a multi-source data fusion and promotion pipeline. There were much easier ways of doing this. Originally I had planned on rolling a single barebones Go app to do everything and just speak to what a production service would need to consider. After about 20 minutes I realized it'd be more work to do that than to use existing OSS meant for this, and an opportunity to learn technologies from the JD I hadn't used a lot.

Collection, transport, processing, and review are separate planes so none of them re-implements the others' DAG. Vector stops at an envelope on Kafka `raw`. Fusion assigns `quarantined | pending_review | promoted`. Downstream `GET /events` only sees promoted. A forwarder would push raw records through and skip that barrier.

## Connector / Adaptor Pattern
Vector is a project I discovered at a previous employer and wanted an excuse to use. I also think it fits this use case: high-performance (Rust), little overhead compared to NiFi (fewer features and less of a UI). You define sources, transforms, and sinks in config, and can exec custom code when a generic connector isn't enough (for example a REST poll with non-standard auth). That ensures connectors are extensible and pluggable.

Adaptors live in `fusion/`, a Python library Airflow imports as a single DAG node. Airflow sees one black box; inside it is Map(normalize) → Partition(validate) → Reduce(fuse) → Assign(status) → upsert. `normalize.py` is only the map: per-source field mapping, timestamp parse, OSINT extract, and fan-out (event C5). Merge is `fuse.py`. First status is `policy.assign_status`. Human promote is the Go API, not this library.

A generic `_normalize_generic` already covers unknown `source_name` values and unknown keys survive in `extras`. Custom `_normalize_source_*` is only when keys differ.

If Source D were a new external HTTP feed, that would just mean a new Vector source + envelope remap with `source_name=source_d`. If the payload shape differs, add `_normalize_source_d`. Airflow, the API, and Kafka topic names do not change. Putting collection inside Airflow would be more "one DAG," but it would give processing a route to the OSINT host, which is the opposite of the isolation I wanted and introduces a hard coupling between collection and processing.

## Adversarial Cases
X1, X2, and B6 fail are malformed, and thus quarantined. B5's timestamp is normalized and becomes `2026-01-01T10:00:00Z` - the same logical event as A1. The rest needed actual architectural decisions.

### Deduplication
Two planted duplicates: A1 & B5, and B4 & C8. Identity is content-based, not via an external systems UUID. A canonical key is made via `sha256(entity|event_type|location|UTC timestamp)`. Description is not in the key, which is why C8's free text can enrich B4 instead of splitting it.

Dedup is a reduce in `fuse()`, the first candidate creates the event; later ones with the same hash append `{source_name, source_record_id}` and fill gaps (OSINT description wins when present). Across DAG runs, Postgres upserts on that id. Fields refresh and `event_sources` are rewritten from the current batch. An already-`promoted` row is not demoted (`CASE WHEN events.status = 'promoted'`). This is part of the idempotency req.

### Schema Drift
C7 introduces `confidence`, which no other source has. Ingest must not break: unknown fields go in `extras`. I implemented a second criteria for promotion based on confidence although it's not necessary since all OSINT isn't autopromoted and confidence is not a required field.

### Entity Extraction
Foxtrot appears in no other source. Closed word-list matching on Source C text is enough to extract it, so ingest does not need a special case. Policy still holds the row: OSINT-only and `confidence` 0.42 → `pending_review` until a reviewer promotes or `DEMO_AUTOPROMOTE=true`. Future state I think a tiered extractor (cue phrases, NER, embeddings, LLM) would replace the word list in normalize.

### Multi-Entity Extraction
C5 mentions alpha and bravo. The split is fan-out vs one multi-entity row. I fan out in normalize: two candidates, two identity hashes, same `source_c:5` provenance, both `pending_review`. Each row keeps a singular `entity` so `GET /entities/{entity}` stays simple and a reviewer can promote alpha without bravo. I also chose to fan out because I think a dedicated relation graph would be in a production system and having those types of connections live in multiple places would be messy.

## Workflow and HITL
Pipeline stages are ingest → process/enrich → validate/review → promote. Vector owns ingest. Airflow owns process, schema validation, fuse, and the initial status. The DAG does not wait on a human so review and promote are record state in Postgres via the Go API + React console, and internal corroboration auto-promotes (B4 + C8).

`GET /events` is promoted-only. Reviewer/admin `POST /events/{id}/promote` flips `pending_review` → `promoted`. Analysts never see pending or quarantined (404 on a hidden id so we don't leak existence of records; 403 only on a named route they are not allowed to call).

## Retries, Transient Failures, and Operational Discretion
This is the part I spent the least time on, but there's a foundation to build on and I took notes on what I'd do next.

### Collector
Source C is Vector `http_client`: 30s scrape, 5s timeout. Timeouts and 429s retry on the next interval, not an in-process sleep. Vector's HTTP source cannot jitter, and the throttle transform only rate limits internally between vector stages. What I'd do next is exec a small Python client (same pattern as Source A's `exec cat`) with a lib like tenacity for jitter,  exponential backoff, and rotating User-Agents. Successful and failed scrapes both land on `audit.ingest`.

Only Vector sits on `collection` and talks to the simulator. The review API is on `core` and is not a Kafka client, so a stolen analyst JWT cannot scrape OSINT. Vector cannot reach Postgres.

### Pipeline
Unreadable Kafka values go to `dead-letter` and are not retried. Readable-but-invalid records are quarantined. A crashed DAG is neither of those: extract does not commit offsets, so the next run re-reads `raw` and upserts by identity. Downstream `GET /events` still only sees promoted, so a failed run does not leak a partial promote set.

## Extra Credit
- Keycloak password grants for users and bearer tokens for the API
- Basic RBAC and segmentation via docker networks (collection, bus, core, observe)
- Basic tracing, metrics, logs

## Next Steps (no specific order)
- Jitter / exponential backoff on the OSINT scrape; randomized User-Agents
- Policy-as-data (YAML/OPA) evaluated at assign and at promote, instead of more branches in `assign_status`
- Tiered entity extraction (word list → cue phrase/grammar → NER → embeddings → LLM)
- Schema versioning for extras / drift
- Kafka ACLs
- Postgres RLS mirroring API roles
- Kafka tuning if volume was higher
- HITL tracing; prom alertmanager on OSINT error rate and DAG failures

## Additional Thoughts
- More kafka topics between DAG stages seemed nice but introduces latency and coordination overhead, not really how airflow is architected.
- Kinda skipped over near time linking because for this dataset it's simple enough but can become dangerous in a production system if you're overzealous with fuzzy timestamp matching.
- Gonna look into why vectors doesn't support jitter at a minimum, maybe try and contribute if there's no reason they've avoided it.
- I initially was gonna use NiFi since that was another tech in the JD I don't have experience with but it seemed like way overkill once I started to use it.
- Plenty of opportunity for agentic workflows to do things like entity extraction, deduping, and promotion as advisory with a confidence score.
- Entity extraction could have a promotion workflow as well given you implement a tiered approach and fall to one of the later methods.