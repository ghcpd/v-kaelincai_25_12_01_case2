"""Flaky service package exposing slugify_name and batch_slugify."""

from .randomizer import slugify_name, batch_slugify

__all__ = ["slugify_name", "batch_slugify"]
