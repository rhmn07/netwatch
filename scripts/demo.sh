#!/usr/bin/env bash
# Run the full demo locally (no Docker needed): fake devices + monitor + dashboard.
# Ctrl+C stops everything.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements-dev.txt
fi

export DATABASE_URL="sqlite:///netwatch-demo.db"
PORT="${PORT:-8000}"
pids=()
trap 'kill "${pids[@]}" 2>/dev/null' EXIT

.venv/bin/python -m simulator.fake_devices --chaos & pids+=($!)
sleep 1
.venv/bin/python -m netwatch.monitor --config devices.demo.yaml & pids+=($!)
PORT="$PORT" .venv/bin/python -m netwatch.web & pids+=($!)

echo "Dashboard: http://localhost:$PORT  (a random device will fail every ~30s)"
wait
