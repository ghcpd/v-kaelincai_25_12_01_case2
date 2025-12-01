import sys, os, json, time, random
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
from sluggify_service.service import SlugService

LOG_FILE = os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')), 'logs', 'log_post.json')

svc = SlugService()
log_entries = []

def log(event):
    log_entries.append(event)

# Simulate 20 requests
for i in range(1, 21):
    name = random.choice(["Hello World", "Hello World", "Another Name", "Appointment #42"]) if i%4==0 else f"Name {i}"
    idkey = None
    if random.random() < 0.2:
        idkey = f"id-{i%5}"
    t0 = time.time()
    slug, info = svc.slugify(name, ensure_unique=False, idempotency_key=idkey, request_id=str(uuid := os.urandom(4).hex()))
    t1 = time.time()
    entry = {
        "timestamp": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t1)),
        "service": "sluggify-service",
        "level": "INFO",
        "request_id": info.request_id,
        "idempotency_key": idkey,
        "name": name,
        "slug": slug,
        "event": "slug_created",
        "duration_ms": (t1 - t0) * 1000,
    }
    log(entry)

os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
with open(LOG_FILE, 'w') as f:
    json.dump(log_entries, f, indent=2)
print('Wrote logs to', LOG_FILE)
