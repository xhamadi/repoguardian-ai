#!/usr/bin/env bash
# Starts two throw-away servers (one with the test-only stub model, one with AI unavailable), runs the browser
# checks, then stops the servers. Requires: python deps installed, `npm i playwright`, a Chromium for Playwright, Chrome or Edge.
set -euo pipefail
cd "$(dirname "$0")/.."
WORK="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$WORK"' EXIT
(cd backend && python ../e2e/serve_e2e.py --port 8801 --workdir "$WORK/ai" --ai) &
(cd backend && python ../e2e/serve_e2e.py --port 8802 --workdir "$WORK/noai") &
for port in 8801 8802; do
  for _ in $(seq 1 60); do curl -sf "http://127.0.0.1:$port/api/v1/health" >/dev/null && break; sleep 0.5; done
done
node e2e/e2e.js http://127.0.0.1:8801 http://127.0.0.1:8802 "$WORK/ai/fixture.zip" "${E2E_OUT:-$WORK/out}"
