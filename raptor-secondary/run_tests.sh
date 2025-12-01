#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR=$(cd "$(dirname "$0")" && pwd)
LOG_DIR="$ROOT_DIR/logs"
RESULTS_DIR="$ROOT_DIR/results"
mkdir -p "$LOG_DIR" "$RESULTS_DIR"
LOG_FILE="$LOG_DIR/log_post.txt"
RESULTS_FILE="$RESULTS_DIR/results_post.json"

PYTHON=${PYTHON:-python}
$PYTHON -m pytest -q "$ROOT_DIR/tests" | tee "$LOG_FILE"
EXIT_CODE=${PIPESTATUS[0]:-0}

# Minimal results JSON
cat > "$RESULTS_FILE" <<EOF
{
  "exit_code": $EXIT_CODE,
  "log_file": "logs/log_post.txt",
  "timestamp": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF

exit $EXIT_CODE
