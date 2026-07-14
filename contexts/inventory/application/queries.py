"""Read models for inventory balances."""
from inventory_management import InventoryService

def list_balances(service: InventoryService, *, material_id: str | None = None, location_id: str | None = None):
    return [balance for balance in service.inventories.all()
            if (material_id is None or balance.material_id == material_id)
            and (location_id is None or balance.location_id == location_id)]
