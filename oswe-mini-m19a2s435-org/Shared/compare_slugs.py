import json
from src.slug_service.slugify import batch_slugify, SlugStore

legacy_names = json.load(open('..\\issue_project\\data\\sample_names.json','r'))
new_batch = batch_slugify(legacy_names, ensure_unique=False)
print('New batch:', new_batch)
