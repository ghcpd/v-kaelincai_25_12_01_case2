#!/usr/bin/env bash
# Build and run tests, then generate a simple compare report
./setup.sh
./run_tests.sh
python - << 'PY'
import json, pathlib
root = pathlib.Path('.').resolve()
# For demo, produce minimal metrics
print('Tests completed. Check results/pytest_results.xml')
PY
