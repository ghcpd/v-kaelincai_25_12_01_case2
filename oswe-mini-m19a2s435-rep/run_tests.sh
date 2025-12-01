#!/usr/bin/env bash
# Run pytest and collect artifacts
set -euo pipefail
ROOT=$(dirname "$0")
cd "$ROOT"

# Create results dir
mkdir -p results
mkdir -p logs

pytest -q --maxfail=1 || true

# Collect test output summary
python - <<'PY'
import json, subprocess, sys
p = subprocess.run([sys.executable, '-m', 'pytest', '--maxfail=1', '-q', '--tb=no', '--durations=10'], capture_output=True, text=True)
# For simplicity, write output
with open('results/results_post.txt','w',encoding='utf-8') as f:
    f.write(p.stdout)
print('Wrote results_post.txt')
PY

echo "Done. Results in results/"
