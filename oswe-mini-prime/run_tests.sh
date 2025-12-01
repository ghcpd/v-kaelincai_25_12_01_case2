#!/usr/bin/env bash
set -e
echo "Running pytest..."
python -m pytest -q
echo "Collecting metrics..."
python scripts/collect_metrics.py
echo "Done."
