# Minimal package for slug service
from .service import SlugService, slugify_basic, slugify

__all__ = ["SlugService", "slugify_basic", "slugify"]
