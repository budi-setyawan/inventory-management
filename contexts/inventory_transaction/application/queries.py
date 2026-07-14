"""Read models for inventory transaction history."""
from inventory_management import InventoryService

def list_transactions(service: InventoryService, *, material_id: str | None = None, include_cancelled: bool = True):
    return [transaction for transaction in service.transactions.all()
            if (material_id is None or transaction.material_id == material_id)
            and (include_cancelled or not transaction.cancelled)]
