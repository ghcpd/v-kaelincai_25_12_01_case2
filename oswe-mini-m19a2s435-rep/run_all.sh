#!/usr/bin/env bash
set -euo pipefail
ROOT=$(dirname "$0")
cd "$ROOT"

mkdir -p results

# Run legacy project tests
echo "Running legacy project tests..."
pushd ../issue_project >/dev/null
python -m pytest -q --maxfail=1 > "$ROOT/results/results_pre.txt" || true
popd >/dev/null

# Run v2 project tests
echo "Running v2 project tests..."
python -m pytest -q --maxfail=1 > "$ROOT/results/results_post.txt" || true

# Basic comparison
python - <<'PY'
from pathlib import Path
pre = Path('results/results_pre.txt').read_text() if Path('results/results_pre.txt').exists() else ''
post = Path('results/results_post.txt').read_text() if Path('results/results_post.txt').exists() else ''
wins = {'pre': pre.count('passed'), 'post': post.count('passed')}
print('Summary:')
print('Legacy passed count approx:', wins['pre'])
print('V2 passed count approx:', wins['post'])
PY

echo "All done. See results/ for details"
