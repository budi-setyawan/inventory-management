from decimal import Decimal

import pytest

from inventory_management import InventoryError, InventoryService, TrackingMode, TransactionType, create_session_factory


@pytest.fixture
def ims() -> InventoryService:
    return InventoryService(create_session_factory('sqlite:///:memory:'))


@pytest.fixture
def stock_context(ims: InventoryService):
    category = ims.create_category('FIBER', 'Fiber')
    material = ims.create_material('FIB-01', 'Optical fiber', 'kg', category_id=category.id)
    lot = ims.create_lot(material.id, 'LOT-001')
    warehouse = ims.create_warehouse('MAIN', 'Main warehouse')
    receiving = ims.create_location(warehouse.id, 'RECV', 'Receiving')
    production = ims.create_location(warehouse.id, 'PROD', 'Production')
    return material, lot, receiving, production


def test_receive_issue_transfer_reserve_and_transaction_audit(ims, stock_context):
    material, lot, receiving, production = stock_context
    ims.receive(material.id, receiving.id, '10.5', lot_id=lot.id, reference='PO-001')
    ims.reserve(material.id, receiving.id, '2.5', lot_id=lot.id, reference='WO-001')
    ims.issue(material.id, receiving.id, '2.5', lot_id=lot.id, consume_reservation=True)
    transfer = ims.transfer(material.id, receiving.id, production.id, '4', lot_id=lot.id)
    assert transfer.transaction_type is TransactionType.TRANSFER
    balances = {item.location_id: item for item in ims.list_inventory()}
    assert balances[receiving.id].on_hand == Decimal('4.0000')
    assert balances[production.id].on_hand == Decimal('4.0000')
    assert balances[receiving.id].reserved == Decimal('0.0000')
    assert len(ims.list_transactions()) == 4


def test_inventory_cannot_be_negative_or_over_reserved(ims, stock_context):
    material, lot, receiving, _ = stock_context
    ims.receive(material.id, receiving.id, 1, lot_id=lot.id)
    with pytest.raises(InventoryError, match='insufficient'):
        ims.issue(material.id, receiving.id, 2, lot_id=lot.id)
    with pytest.raises(InventoryError, match='insufficient'):
        ims.reserve(material.id, receiving.id, 2, lot_id=lot.id)


def test_unit_is_bound_to_lot_and_cannot_be_consumed_twice(ims):
    material = ims.create_material('REEL-01', 'Cable reel', 'ea', tracking_mode=TrackingMode.UNIT)
    lot = ims.create_lot(material.id, 'REEL-LOT')
    warehouse = ims.create_warehouse('MAIN', 'Main')
    location = ims.create_location(warehouse.id, 'STAGE', 'Staging')
    ims.receive(material.id, location.id, 2, lot_id=lot.id, unit_serial_numbers=['REEL-0001', 'REEL-0002'])
    consumed = ims.consume(material.id, location.id, 1, lot_id=lot.id, unit_serial_numbers=['REEL-0001'])
    assert consumed.transaction_type is TransactionType.CONSUME
    with pytest.raises(InventoryError, match='already consumed'):
        ims.consume(material.id, location.id, 1, lot_id=lot.id, unit_serial_numbers=['REEL-0001'])


def test_produced_units_are_returned_to_inventory(ims):
    material = ims.create_material('FG-01', 'Finished cable', 'ea', tracking_mode=TrackingMode.UNIT)
    lot = ims.create_lot(material.id, 'FG-LOT')
    warehouse = ims.create_warehouse('FIN', 'Finished goods')
    location = ims.create_location(warehouse.id, 'FG-A', 'Finished goods A')
    transaction = ims.produce(material.id, location.id, 2, lot_id=lot.id, unit_serial_numbers=['FG-001', 'FG-002'])
    assert transaction.transaction_type is TransactionType.PRODUCE
    assert ims.list_inventory()[0].on_hand == Decimal('2.0000')
