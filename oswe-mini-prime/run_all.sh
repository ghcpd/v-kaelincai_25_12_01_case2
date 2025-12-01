#!/usr/bin/env bash
set -e
start=$(python - <<'PY'
import time
print(time.time())
PY)
# Run original project's tests
python -m pytest -q ../issue_project/tests/test_randomizer.py || true
rc=$?
end=$(python - <<'PY'
import time, json
print(time.time())
PY)
python - <<PY
import json
start = float(${start})
end = float(${end})
res = {
  'pre': {'exit_code': ${rc}, 'start': start, 'end': end},
}
with open('results/results_pre.json', 'w') as f:
    json.dump(res, f, indent=2)
print('wrote results/results_pre.json')
PY

# Run new project's tests
python -m pytest -q tests/test_service.py || true
rc2=$?
end2=$(python - <<'PY'
import time
print(time.time())
PY)
python - <<PY
import json
start = float(${end})
end = float(${end2})
res = {
  'post': {'exit_code': ${rc2}, 'start': start, 'end': end},
}
with open('results/results_post.json', 'w') as f:
    json.dump(res, f, indent=2)
print('wrote results/results_post.json')
PY

# Aggregate
python - <<PY
import json,sys
rp='results/results_post.json'
pre='results/results_pre.json'
try:
  with open(pre) as f: a=json.load(f)
except FileNotFoundError:
  a={}
try:
  with open(rp) as f: b=json.load(f)
except FileNotFoundError:
  b={}
agg={'pre': a.get('pre', {}), 'post': b.get('post', {})}
with open('results/aggregated_metrics.json', 'w') as f: json.dump(agg, f, indent=2)
print('wrote results/aggregated_metrics.json')
PY
