#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TOKEN="$("$ROOT/scripts/token.sh" reviewer)"
ids=$(curl -sS -H "Authorization: Bearer ${TOKEN}" http://localhost:8080/events/pending-review | python3 -c "import json,sys; print(' '.join(e['id'] for e in json.load(sys.stdin)))")
for id in $ids; do
  echo "promoting ${id}"
  curl -sS -X POST -H "Authorization: Bearer ${TOKEN}" "http://localhost:8080/events/${id}/promote" >/dev/null
done
echo "done"
