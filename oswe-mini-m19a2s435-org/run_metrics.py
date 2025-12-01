import json
import pathlib

# Very simple metrics aggregator - read junit xml or pytest results and summarize
# For this demo read results/pytest_results.xml if exists
root = pathlib.Path(__file__).resolve().parent
results_file = root / 'results' / 'pytest_results.xml'
metrics = {'tests_passed': None, 'error': None}
if results_file.exists():
    text = results_file.read_text(encoding='utf-8')
    metrics['raw'] = text[:2000]
else:
    metrics['error'] = 'No pytest results found'

(root / 'results' / 'results_post.json').write_text(json.dumps(metrics, indent=2))
print('Wrote results_post.json')
