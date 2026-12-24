#!/usr/bin/env bash
set -euo pipefail
PROM=${PROM_URL:-http://localhost:9090}
query() { curl --fail --silent --show-error --get "$PROM/api/v1/query" --data-urlencode "query=$1"; }
for i in $(seq 1 18); do
  up=$(query 'up{job="rag-app"}' | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 0)")
  if [ "$up" = "1" ]; then
    metric=$(query 'rag_requests_total' | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(1 if r else 0)")
    if [ "$metric" = "1" ]; then echo "Prometheus target UP and rag_requests_total is available"; exit 0; fi
  fi
  sleep 5
done
echo "Prometheus target or application metrics did not become available" >&2
exit 1
