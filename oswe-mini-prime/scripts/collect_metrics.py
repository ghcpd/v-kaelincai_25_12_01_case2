import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
from sluggify_service.service import SlugService
import json

svc = SlugService()
# generate traffic
for name in ["A","A","B","C"]:
    svc.slugify(name, ensure_unique=False)
# uniqueness
svc.slugify("A", ensure_unique=True, idempotency_key=None)
# idempotency key repeated
svc.slugify("B", ensure_unique=True, idempotency_key="idem123")
svc.slugify("B", ensure_unique=True, idempotency_key="idem123")

metrics = svc.metrics
metrics['outbox_size'] = len(svc.outbox)
repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
results_dir = os.path.join(repo_root, 'results')
os.makedirs(results_dir, exist_ok=True)
with open(os.path.join(results_dir, 'results_post.json'), 'w') as f:
    json.dump({'metrics': metrics, 'outbox': svc.outbox}, f, indent=2)
print('Wrote results to results_post.json')
