"""Domain exception types."""
from inventory_management import InventoryError

class NotFoundError(InventoryError): pass
class ValidationError(InventoryError): pass
