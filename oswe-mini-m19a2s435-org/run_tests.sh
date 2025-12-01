#!/usr/bin/env bash
# Run pytest suite and print json results
.venv/bin/pytest -q --disable-warnings --maxfail=1 --junitxml=results/pytest_results.xml
