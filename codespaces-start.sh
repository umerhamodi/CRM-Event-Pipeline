#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
url=http://127.0.0.1:8000/
alive() { curl -fsS --max-time 1 "$url" >/dev/null; }
if alive; then echo "Dashboard already running at $url"; exit 0; fi
nohup python app.py --host 0.0.0.0 --port 8000 </dev/null >/tmp/portfolio-dashboard.log 2>&1 &
pid=$!
for _ in {1..20}; do
  if alive; then echo "Dashboard ready at http://localhost:8000/"; exit 0; fi
  if ! kill -0 "$pid" 2>/dev/null; then break; fi
  sleep .25
done
cat /tmp/portfolio-dashboard.log >&2
exit 1
