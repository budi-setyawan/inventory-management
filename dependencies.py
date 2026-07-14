"""Application dependency factory."""
from functools import lru_cache
from inventory_management import InventoryService, create_session_factory
from settings import settings

@lru_cache(maxsize=1)
def get_inventory_service() -> InventoryService:
    return InventoryService(create_session_factory(settings.database_url))
