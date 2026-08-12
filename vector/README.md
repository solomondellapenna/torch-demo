# Vector collection agent

Ingest-only. Emits the Kafka envelope to `raw`; HTTP attempts to `audit.ingest`.
Does not normalize, fuse, or promote.

Source D: add a `sources` block and an envelope remap with `source_name=source_d`.
