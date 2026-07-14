"""Inventory Management System entry point.

The application intentionally starts with an in-memory service so it works out
of the box.  Framework-specific UI adapters can be added without changing the
domain API.
"""
from inventory_management import InventoryService


def create_application() -> InventoryService:
    """Create a fresh application service instance."""
    return InventoryService()


if __name__ == "__main__":
    print("Inventory Management System is ready. Use create_application() to begin.")
