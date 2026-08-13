#!/usr/bin/env bash
set -euo pipefail
# Usage: ./scripts/token.sh analyst|reviewer|admin
USER="${1:-analyst}"
PASS="${USER}-pass"
curl -sS -X POST "http://localhost:8082/realms/torch/protocol/openid-connect/token" \
  -d "client_id=review-api" \
  -d "username=${USER}" \
  -d "password=${PASS}" \
  -d "grant_type=password" | python3 -c "import json,sys; print(json.load(sys.stdin)['access_token'])"
