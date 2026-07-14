"""Application dependency factory."""
from functools import lru_cache
from inventory_management import InventoryService

@lru_cache(maxsize=1)
def get_inventory_service() -> InventoryService:
    return InventoryService()
