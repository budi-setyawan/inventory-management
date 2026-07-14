import unittest

from inventory_management import InventoryError, InventoryService, MaterialLot, MaterialUnit


class InventoryManagementTests(unittest.TestCase):
 def test_receive_reserve_issue_transfer_and_adjustment(self) -> None:
    service = InventoryService()
    service.receive("MAT-01", "RECEIVING", "10", reference="PO-1")
    service.reserve("MAT-01", "RECEIVING", 3)
    service.issue("MAT-01", "RECEIVING", 3, consume_reservation=True)
    service.transfer("MAT-01", "RECEIVING", "PRODUCTION", 2)
    service.adjust("MAT-01", "PRODUCTION", 1)

    balances = {balance.location_id: balance for balance in service.inventories.all()}
    self.assertEqual(balances["RECEIVING"].on_hand, 5)
    self.assertEqual(balances["RECEIVING"].reserved, 0)
    self.assertEqual(balances["PRODUCTION"].on_hand, 3)
    self.assertEqual(len(service.transactions.all()), 5)


 def test_inventory_cannot_be_negative_or_reserved_beyond_availability(self) -> None:
    service = InventoryService()
    service.receive("MAT-01", "A-01", 2)
    with self.assertRaises(InventoryError):
        service.issue("MAT-01", "A-01", 3)

    with self.assertRaises(InventoryError):
        service.reserve("MAT-01", "A-01", 3)


 def test_material_unit_cannot_be_consumed_twice(self) -> None:
    unit = MaterialUnit(MaterialLot("MAT-01", "LOT-01").id, "SERIAL-01")
    unit.consume()
    with self.assertRaises(InventoryError):
        unit.consume()

 def test_transaction_can_be_cancelled_once(self) -> None:
    service = InventoryService()
    received = service.receive("MAT-01", "A-01", 2)
    service.cancel(received.id)
    balance = service.inventories.all()[0]
    self.assertEqual(balance.on_hand, 0)
    with self.assertRaises(InventoryError):
        service.cancel(received.id)

 def test_produced_stock_can_be_consumed(self) -> None:
    service = InventoryService()
    produced = service.produce("FG-01", "FINISHED", 2)
    consumed = service.consume("FG-01", "FINISHED", 1)
    self.assertEqual(produced.transaction_type.value, "produce")
    self.assertEqual(consumed.transaction_type.value, "consume")
    self.assertEqual(service.inventories.all()[0].on_hand, 1)
