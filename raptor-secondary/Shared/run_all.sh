#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR=$(cd "$(dirname "$0")/.." && pwd)
PRE_DIR="$ROOT_DIR/../issue_project"
POST_DIR="$ROOT_DIR"
RESULTS_DIR="$ROOT_DIR/Shared/results"
mkdir -p "$RESULTS_DIR"

PYTHON=${PYTHON:-python}

# Legacy (pre) tests
pushd "$PRE_DIR" >/dev/null
$PYTHON -m pip install --upgrade pip >/dev/null
$PYTHON -m pip install -r requirements.txt >/dev/null
PRE_LOG="$RESULTS_DIR/pre_log.txt"
$PYTHON -m pytest -q | tee "$PRE_LOG"
PRE_EXIT=${PIPESTATUS[0]:-0}
cat > "$RESULTS_DIR/results_pre.json" <<EOF
{"exit_code": $PRE_EXIT, "log_file": "Shared/results/pre_log.txt"}
EOF
popd >/dev/null

# New (post) tests
pushd "$POST_DIR" >/dev/null
$PYTHON run_tests.py | tee "$RESULTS_DIR/post_log.txt"
POST_EXIT=${PIPESTATUS[0]:-0}
cat > "$RESULTS_DIR/results_post.json" <<EOF
{"exit_code": $POST_EXIT, "log_file": "Shared/results/post_log.txt"}
EOF
popd >/dev/null

# Aggregated metrics (placeholder)
cat > "$RESULTS_DIR/aggregated_metrics.json" <<EOF
{
  "pre": {"exit_code": $PRE_EXIT},
  "post": {"exit_code": $POST_EXIT}
}
EOF

exit $(( PRE_EXIT + POST_EXIT ))
