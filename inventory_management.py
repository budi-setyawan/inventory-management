"""A small, dependency-free inventory management domain.

The context modules re-export these types so the project can later replace this
in-memory implementation with SQLAlchemy without changing business behaviour.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Dict, Iterable, Optional
from uuid import uuid4


class InventoryError(ValueError):
    """Raised when an operation would violate an inventory business rule."""


def _id() -> str:
    return str(uuid4())


def quantity(value: object) -> Decimal:
    """Convert a numeric input to a non-lossy decimal quantity."""
    try:
        return Decimal(str(value))
    except Exception as exc:
        raise InventoryError("quantity must be numeric") from exc


@dataclass
class MaterialCategory:
    name: str
    code: str = ""
    id: str = field(default_factory=_id)
    active: bool = True

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.code = (self.code or self.name).strip().upper()
        if not self.name or not self.code:
            raise InventoryError("category name and code are required")


@dataclass
class MaterialDefinition:
    code: str
    name: str
    unit: str
    category_id: Optional[str] = None
    id: str = field(default_factory=_id)
    active: bool = True

    def __post_init__(self) -> None:
        self.code, self.name, self.unit = self.code.strip().upper(), self.name.strip(), self.unit.strip()
        if not all((self.code, self.name, self.unit)):
            raise InventoryError("material code, name, and unit are required")


@dataclass
class MaterialLot:
    material_id: str
    lot_number: str
    expiry_date: Optional[date] = None
    id: str = field(default_factory=_id)
    active: bool = True

    def __post_init__(self) -> None:
        self.lot_number = self.lot_number.strip()
        if not self.material_id or not self.lot_number:
            raise InventoryError("material id and lot number are required")

    @property
    def expired(self) -> bool:
        return self.expiry_date is not None and self.expiry_date < date.today()


@dataclass
class MaterialUnit:
    lot_id: str
    serial_number: str
    id: str = field(default_factory=_id)
    consumed: bool = False

    def __post_init__(self) -> None:
        self.serial_number = self.serial_number.strip()
        if not self.lot_id or not self.serial_number:
            raise InventoryError("lot id and serial number are required")

    def consume(self) -> None:
        if self.consumed:
            raise InventoryError("material unit has already been consumed")
        self.consumed = True


@dataclass
class Warehouse:
    code: str
    name: str
    id: str = field(default_factory=_id)
    active: bool = True

    def __post_init__(self) -> None:
        self.code, self.name = self.code.strip().upper(), self.name.strip()
        if not self.code or not self.name:
            raise InventoryError("warehouse code and name are required")


@dataclass
class WarehouseLocation:
    warehouse_id: str
    code: str
    name: str = ""
    id: str = field(default_factory=_id)
    active: bool = True

    def __post_init__(self) -> None:
        self.code = self.code.strip().upper()
        if not self.warehouse_id or not self.code:
            raise InventoryError("warehouse id and location code are required")


@dataclass
class Inventory:
    material_id: str
    location_id: str
    lot_id: Optional[str] = None
    on_hand: Decimal = field(default_factory=lambda: Decimal("0"))
    reserved: Decimal = field(default_factory=lambda: Decimal("0"))
    id: str = field(default_factory=_id)

    def __post_init__(self) -> None:
        self.on_hand, self.reserved = quantity(self.on_hand), quantity(self.reserved)
        if not self.material_id or not self.location_id or self.on_hand < 0 or self.reserved < 0 or self.reserved > self.on_hand:
            raise InventoryError("invalid inventory balance")

    @property
    def available(self) -> Decimal:
        return self.on_hand - self.reserved

    def receive(self, amount: object) -> None:
        amount = quantity(amount)
        if amount <= 0: raise InventoryError("quantity must be positive")
        self.on_hand += amount

    def reserve(self, amount: object) -> None:
        amount = quantity(amount)
        if amount <= 0 or amount > self.available: raise InventoryError("insufficient available inventory")
        self.reserved += amount

    def release(self, amount: object) -> None:
        amount = quantity(amount)
        if amount <= 0 or amount > self.reserved: raise InventoryError("invalid reservation release")
        self.reserved -= amount

    def remove(self, amount: object, *, use_reservation: bool = False) -> None:
        amount = quantity(amount)
        limit = self.reserved if use_reservation else self.available
        if amount <= 0 or amount > limit: raise InventoryError("insufficient inventory")
        self.on_hand -= amount
        if use_reservation: self.reserved -= amount


class TransactionType(str, Enum):
    RECEIVE = "receive"
    ISSUE = "issue"
    TRANSFER = "transfer"
    RESERVE = "reserve"
    RELEASE = "release"
    CONSUME = "consume"
    PRODUCE = "produce"
    ADJUST = "adjust"
    CANCEL = "cancel"


@dataclass
class InventoryTransaction:
    transaction_type: TransactionType | str
    material_id: str
    quantity: Decimal
    source_location_id: Optional[str] = None
    destination_location_id: Optional[str] = None
    lot_id: Optional[str] = None
    reference: Optional[str] = None
    id: str = field(default_factory=_id)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    cancelled: bool = False

    def __post_init__(self) -> None:
        self.transaction_type = TransactionType(self.transaction_type)
        self.quantity = quantity(self.quantity)
        if not self.material_id or self.quantity == 0:
            raise InventoryError("transaction requires material and a non-zero quantity")


class InMemoryRepository:
    """Simple repository suitable for the dev application and unit tests."""
    def __init__(self) -> None: self._items: Dict[str, object] = {}
    def add(self, item: object) -> object:
        item_id = getattr(item, "id", None)
        if not item_id: raise InventoryError("repository item must have an id")
        self._items[item_id] = item
        return item
    save = add
    def get(self, item_id: str) -> object:
        try: return self._items[item_id]
        except KeyError as exc: raise InventoryError(f"item not found: {item_id}") from exc
    def all(self) -> list[object]: return list(self._items.values())
    def delete(self, item_id: str) -> None: self._items.pop(item_id, None)


class InventoryService:
    def __init__(self, inventory_repository: Optional[InMemoryRepository] = None,
                 transaction_repository: Optional[InMemoryRepository] = None) -> None:
        self.inventories = inventory_repository or InMemoryRepository()
        self.transactions = transaction_repository or InMemoryRepository()

    def _balance(self, material_id: str, location_id: str, lot_id: Optional[str] = None) -> Inventory:
        for item in self.inventories.all():
            if (item.material_id, item.location_id, item.lot_id) == (material_id, location_id, lot_id): return item
        return self.inventories.add(Inventory(material_id, location_id, lot_id))

    def _record(self, kind: TransactionType, material_id: str, amount: object, source: str | None = None,
                destination: str | None = None, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        tx = InventoryTransaction(kind, material_id, quantity(amount), source, destination, lot_id, reference)
        return self.transactions.add(tx)

    def receive(self, material_id: str, location_id: str, amount: object, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        self._balance(material_id, location_id, lot_id).receive(amount)
        return self._record(TransactionType.RECEIVE, material_id, amount, destination=location_id, lot_id=lot_id, reference=reference)
    def produce(self, material_id: str, location_id: str, amount: object, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        """Add finished goods created by production to stock."""
        self._balance(material_id, location_id, lot_id).receive(amount)
        return self._record(TransactionType.PRODUCE, material_id, amount, destination=location_id, lot_id=lot_id, reference=reference)

    def issue(self, material_id: str, location_id: str, amount: object, lot_id: str | None = None, reference: str | None = None, *, consume_reservation: bool = False) -> InventoryTransaction:
        self._balance(material_id, location_id, lot_id).remove(amount, use_reservation=consume_reservation)
        return self._record(TransactionType.ISSUE, material_id, amount, source=location_id, lot_id=lot_id, reference=reference)
    def consume(self, *args: object, **kwargs: object) -> InventoryTransaction:
        tx = self.issue(*args, **kwargs); tx.transaction_type = TransactionType.CONSUME; return tx
    def reserve(self, material_id: str, location_id: str, amount: object, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        self._balance(material_id, location_id, lot_id).reserve(amount)
        return self._record(TransactionType.RESERVE, material_id, amount, source=location_id, lot_id=lot_id, reference=reference)
    def release(self, material_id: str, location_id: str, amount: object, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        self._balance(material_id, location_id, lot_id).release(amount)
        return self._record(TransactionType.RELEASE, material_id, amount, source=location_id, lot_id=lot_id, reference=reference)
    def transfer(self, material_id: str, source_location_id: str, destination_location_id: str, amount: object, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        if source_location_id == destination_location_id: raise InventoryError("transfer locations must differ")
        self._balance(material_id, source_location_id, lot_id).remove(amount)
        self._balance(material_id, destination_location_id, lot_id).receive(amount)
        return self._record(TransactionType.TRANSFER, material_id, amount, source_location_id, destination_location_id, lot_id, reference)
    def adjust(self, material_id: str, location_id: str, delta: object, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        delta = quantity(delta); balance = self._balance(material_id, location_id, lot_id)
        if delta > 0: balance.receive(delta)
        elif delta < 0: balance.remove(-delta)
        else: raise InventoryError("adjustment cannot be zero")
        return self._record(TransactionType.ADJUST, material_id, delta, destination=location_id, lot_id=lot_id, reference=reference)

    def cancel(self, transaction_id: str, reference: str | None = None) -> InventoryTransaction:
        """Reverse a transaction when its resulting balance can be safely undone."""
        tx = self.transactions.get(transaction_id)
        if tx.cancelled: raise InventoryError("transaction has already been cancelled")
        amount, lot_id = tx.quantity, tx.lot_id
        if tx.transaction_type in (TransactionType.RECEIVE, TransactionType.PRODUCE):
            self._balance(tx.material_id, tx.destination_location_id, lot_id).remove(amount)
        elif tx.transaction_type in (TransactionType.ISSUE, TransactionType.CONSUME):
            self._balance(tx.material_id, tx.source_location_id, lot_id).receive(amount)
        elif tx.transaction_type == TransactionType.TRANSFER:
            self._balance(tx.material_id, tx.destination_location_id, lot_id).remove(amount)
            self._balance(tx.material_id, tx.source_location_id, lot_id).receive(amount)
        elif tx.transaction_type == TransactionType.RESERVE:
            self._balance(tx.material_id, tx.source_location_id, lot_id).release(amount)
        elif tx.transaction_type == TransactionType.RELEASE:
            self._balance(tx.material_id, tx.source_location_id, lot_id).reserve(amount)
        elif tx.transaction_type == TransactionType.ADJUST:
            self.adjust(tx.material_id, tx.destination_location_id, -amount, lot_id, reference)
        else: raise InventoryError("transaction cannot be cancelled")
        tx.cancelled = True
        return self._record(TransactionType.CANCEL, tx.material_id, amount, tx.source_location_id,
                            tx.destination_location_id, lot_id, reference or tx.reference)
