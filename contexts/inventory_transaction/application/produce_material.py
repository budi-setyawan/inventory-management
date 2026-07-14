"""Produce material use case."""
from inventory_management import InventoryService

class UseCase:
    def __init__(self, service: InventoryService, **request: object) -> None: self.service, self.request = service, request
    def execute(self, **request: object):
        return self.service.produce(**(self.request | request))
