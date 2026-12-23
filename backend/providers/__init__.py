"""Entity-data providers. Select one with the PROVIDER environment variable."""
from __future__ import annotations

from backend.config import Settings
from backend.db import CacheDB
from backend.providers.base import CachedProvider, EntityProvider


def make_provider(settings: Settings, cache: CacheDB, tenant_id: str = "default") -> EntityProvider:
    name = settings.provider.lower()
    if name == "open_data":
        from backend.providers.open_data import OpenDataProvider

        return OpenDataProvider(settings, cache, tenant_id)
    if name == "sayari":
        # Optional adapter: install with `pip install -e ".[sayari]"`
        from backend.providers.sayari import SayariProvider

        return SayariProvider(settings)
    raise ValueError(f"Unknown PROVIDER '{settings.provider}' (expected 'open_data' or 'sayari')")


def make_cached_provider(settings: Settings, cache: CacheDB, tenant_id: str = "default") -> CachedProvider:
    return CachedProvider(make_provider(settings, cache, tenant_id), settings, cache)


__all__ = ["CachedProvider", "EntityProvider", "make_provider", "make_cached_provider"]
