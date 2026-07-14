"""Persistent Inventory Management System domain and application services.

The model is deliberately material-generic: a material definition can describe
fiber, yarn, reels, cable cores, finished goods, or future material types.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Iterator, Sequence
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum as SqlEnum, ForeignKey, Numeric, String, Text, UniqueConstraint, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


class InventoryError(ValueError):
    """Raised when a request violates an IMS business rule."""


def quantity(value: object) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise InventoryError("quantity must be numeric") from exc
    if result <= 0:
        raise InventoryError("quantity must be positive")
    return result


def _id() -> str:
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class TransactionType(str, Enum):
    RECEIVE = "receive"
    ISSUE = "issue"
    TRANSFER = "transfer"
    RESERVE = "reserve"
    RELEASE = "release"
    CONSUME = "consume"
    PRODUCE = "produce"


class TrackingMode(str, Enum):
    NONE = "none"
    LOT = "lot"
    UNIT = "unit"


class MaterialCategory(Base):
    __tablename__ = "material_categories"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    materials: Mapped[list["MaterialDefinition"]] = relationship(back_populates="category")


class MaterialDefinition(Base):
    __tablename__ = "material_definitions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    unit_of_measure: Mapped[str] = mapped_column(String(20))
    tracking_mode: Mapped[TrackingMode] = mapped_column(SqlEnum(TrackingMode), default=TrackingMode.LOT)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    category_id: Mapped[str | None] = mapped_column(ForeignKey("material_categories.id"))
    category: Mapped[MaterialCategory | None] = relationship(back_populates="materials")
    lots: Mapped[list["MaterialLot"]] = relationship(back_populates="material")


class MaterialLot(Base):
    __tablename__ = "material_lots"
    __table_args__ = (UniqueConstraint("material_id", "lot_number", name="uq_lot_material_number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    material_id: Mapped[str] = mapped_column(ForeignKey("material_definitions.id"), index=True)
    lot_number: Mapped[str] = mapped_column(String(80))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    material: Mapped[MaterialDefinition] = relationship(back_populates="lots")
    units: Mapped[list["MaterialUnit"]] = relationship(back_populates="lot")


class Warehouse(Base):
    __tablename__ = "warehouses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    locations: Mapped[list["WarehouseLocation"]] = relationship(back_populates="warehouse")


class WarehouseLocation(Base):
    __tablename__ = "warehouse_locations"
    __table_args__ = (UniqueConstraint("warehouse_id", "code", name="uq_location_warehouse_code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    warehouse_id: Mapped[str] = mapped_column(ForeignKey("warehouses.id"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    warehouse: Mapped[Warehouse] = relationship(back_populates="locations")


class MaterialUnit(Base):
    """A serialised, one-quantity physical unit; it always belongs to one lot."""
    __tablename__ = "material_units"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    lot_id: Mapped[str] = mapped_column(ForeignKey("material_lots.id"), index=True)
    serial_number: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    location_id: Mapped[str | None] = mapped_column(ForeignKey("warehouse_locations.id"))
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    lot: Mapped[MaterialLot] = relationship(back_populates="units")


class Inventory(Base):
    __tablename__ = "inventories"
    __table_args__ = (
        UniqueConstraint("material_id", "location_id", "lot_id", name="uq_inventory_balance"),
        CheckConstraint("on_hand >= 0", name="ck_inventory_non_negative"),
        CheckConstraint("reserved >= 0 AND reserved <= on_hand", name="ck_inventory_reservation"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    material_id: Mapped[str] = mapped_column(ForeignKey("material_definitions.id"), index=True)
    location_id: Mapped[str] = mapped_column(ForeignKey("warehouse_locations.id"), index=True)
    lot_id: Mapped[str | None] = mapped_column(ForeignKey("material_lots.id"), nullable=True, index=True)
    on_hand: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    reserved: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))

    @property
    def available(self) -> Decimal:
        return self.on_hand - self.reserved


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    transaction_type: Mapped[TransactionType] = mapped_column(SqlEnum(TransactionType), index=True)
    material_id: Mapped[str] = mapped_column(ForeignKey("material_definitions.id"), index=True)
    lot_id: Mapped[str | None] = mapped_column(ForeignKey("material_lots.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    source_location_id: Mapped[str | None] = mapped_column(ForeignKey("warehouse_locations.id"))
    destination_location_id: Mapped[str | None] = mapped_column(ForeignKey("warehouse_locations.id"))
    reference: Mapped[str | None] = mapped_column(String(100), index=True)
    note: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


def create_session_factory(database_url: str = "sqlite:///inventory.db") -> sessionmaker[Session]:
    kwargs = {"connect_args": {"check_same_thread": False}} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, future=True, **kwargs)
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


class InventoryService:
    """Transactional use cases. Each mutating operation writes one transaction."""
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    @contextmanager
    def _session(self) -> Iterator[Session]:
        with self.session_factory.begin() as session:
            yield session

    @staticmethod
    def _clean(value: str, field: str) -> str:
        cleaned = value.strip()
        if not cleaned: raise InventoryError(f"{field} is required")
        return cleaned

    def create_category(self, code: str, name: str) -> MaterialCategory:
        with self._session() as s:
            return self._add(s, MaterialCategory(code=self._clean(code, "category code").upper(), name=self._clean(name, "category name")))

    def create_material(self, code: str, name: str, unit_of_measure: str, *, category_id: str | None = None, tracking_mode: TrackingMode | str = TrackingMode.LOT) -> MaterialDefinition:
        with self._session() as s:
            if category_id: self._get(s, MaterialCategory, category_id)
            return self._add(s, MaterialDefinition(code=self._clean(code, "material code").upper(), name=self._clean(name, "material name"), unit_of_measure=self._clean(unit_of_measure, "unit"), category_id=category_id, tracking_mode=TrackingMode(tracking_mode)))

    def create_lot(self, material_id: str, lot_number: str, *, expires_at: datetime | None = None) -> MaterialLot:
        with self._session() as s:
            material = self._get(s, MaterialDefinition, material_id)
            if material.tracking_mode == TrackingMode.NONE: raise InventoryError("untracked material cannot have lots")
            return self._add(s, MaterialLot(material_id=material_id, lot_number=self._clean(lot_number, "lot number"), expires_at=expires_at))

    def create_warehouse(self, code: str, name: str) -> Warehouse:
        with self._session() as s:
            return self._add(s, Warehouse(code=self._clean(code, "warehouse code").upper(), name=self._clean(name, "warehouse name")))

    def create_location(self, warehouse_id: str, code: str, name: str) -> WarehouseLocation:
        with self._session() as s:
            self._get(s, Warehouse, warehouse_id)
            return self._add(s, WarehouseLocation(warehouse_id=warehouse_id, code=self._clean(code, "location code").upper(), name=self._clean(name, "location name")))

    def receive(self, material_id: str, location_id: str, amount: object, *, lot_id: str | None = None, reference: str | None = None, note: str | None = None, unit_serial_numbers: Sequence[str] = ()) -> InventoryTransaction:
        return self._inbound(TransactionType.RECEIVE, material_id, location_id, amount, lot_id, reference, note, unit_serial_numbers)

    def produce(self, material_id: str, location_id: str, amount: object, *, lot_id: str | None = None, reference: str | None = None, note: str | None = None, unit_serial_numbers: Sequence[str] = ()) -> InventoryTransaction:
        """Return production output to inventory, including produced serialised units."""
        return self._inbound(TransactionType.PRODUCE, material_id, location_id, amount, lot_id, reference, note, unit_serial_numbers)

    def _inbound(self, kind: TransactionType, material_id: str, location_id: str, amount: object, lot_id: str | None, reference: str | None, note: str | None, serials: Sequence[str]) -> InventoryTransaction:
        amount = quantity(amount)
        with self._session() as s:
            material, lot = self._validate_stock_identity(s, material_id, location_id, lot_id)
            self._validate_serials(material, amount, serials)
            balance = self._balance(s, material_id, location_id, lot_id)
            balance.on_hand += amount
            self._receive_units(s, lot, location_id, serials)
            return self._transaction(s, kind, material_id, amount, lot_id=lot_id, destination=location_id, reference=reference, note=note)

    def reserve(self, material_id: str, location_id: str, amount: object, *, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        amount = quantity(amount)
        with self._session() as s:
            self._validate_stock_identity(s, material_id, location_id, lot_id)
            balance = self._balance(s, material_id, location_id, lot_id)
            if amount > balance.available: raise InventoryError("insufficient available inventory")
            balance.reserved += amount
            return self._transaction(s, TransactionType.RESERVE, material_id, amount, lot_id=lot_id, source=location_id, reference=reference)

    def release(self, material_id: str, location_id: str, amount: object, *, lot_id: str | None = None, reference: str | None = None) -> InventoryTransaction:
        amount = quantity(amount)
        with self._session() as s:
            balance = self._balance(s, material_id, location_id, lot_id)
            if amount > balance.reserved: raise InventoryError("cannot release more than reserved inventory")
            balance.reserved -= amount
            return self._transaction(s, TransactionType.RELEASE, material_id, amount, lot_id=lot_id, source=location_id, reference=reference)

    def issue(self, material_id: str, location_id: str, amount: object, *, lot_id: str | None = None, reference: str | None = None, note: str | None = None, consume_reservation: bool = False, unit_serial_numbers: Sequence[str] = ()) -> InventoryTransaction:
        return self._outbound(TransactionType.ISSUE, material_id, location_id, amount, lot_id, reference, note, consume_reservation, unit_serial_numbers)

    def consume(self, material_id: str, location_id: str, amount: object, *, lot_id: str | None = None, reference: str | None = None, note: str | None = None, consume_reservation: bool = False, unit_serial_numbers: Sequence[str] = ()) -> InventoryTransaction:
        return self._outbound(TransactionType.CONSUME, material_id, location_id, amount, lot_id, reference, note, consume_reservation, unit_serial_numbers)

    def _outbound(self, kind: TransactionType, material_id: str, location_id: str, amount: object, lot_id: str | None, reference: str | None, note: str | None, consume_reservation: bool, serials: Sequence[str]) -> InventoryTransaction:
        amount = quantity(amount)
        with self._session() as s:
            material, lot = self._validate_stock_identity(s, material_id, location_id, lot_id)
            self._validate_serials(material, amount, serials)
            balance = self._balance(s, material_id, location_id, lot_id)
            limit = balance.reserved if consume_reservation else balance.available
            if amount > limit: raise InventoryError("insufficient inventory")
            balance.on_hand -= amount
            if consume_reservation: balance.reserved -= amount
            self._remove_units(s, lot, location_id, serials, consumed=(kind == TransactionType.CONSUME))
            return self._transaction(s, kind, material_id, amount, lot_id=lot_id, source=location_id, reference=reference, note=note)

    def transfer(self, material_id: str, source_location_id: str, destination_location_id: str, amount: object, *, lot_id: str | None = None, reference: str | None = None, note: str | None = None, unit_serial_numbers: Sequence[str] = ()) -> InventoryTransaction:
        amount = quantity(amount)
        if source_location_id == destination_location_id: raise InventoryError("source and destination locations must differ")
        with self._session() as s:
            material, lot = self._validate_stock_identity(s, material_id, source_location_id, lot_id)
            self._get(s, WarehouseLocation, destination_location_id)
            self._validate_serials(material, amount, unit_serial_numbers)
            source = self._balance(s, material_id, source_location_id, lot_id)
            if amount > source.available: raise InventoryError("insufficient available inventory")
            source.on_hand -= amount
            self._balance(s, material_id, destination_location_id, lot_id).on_hand += amount
            self._move_units(s, lot, source_location_id, destination_location_id, unit_serial_numbers)
            return self._transaction(s, TransactionType.TRANSFER, material_id, amount, lot_id=lot_id, source=source_location_id, destination=destination_location_id, reference=reference, note=note)

    def list_inventory(self) -> list[Inventory]:
        with self.session_factory() as s: return list(s.scalars(select(Inventory).order_by(Inventory.material_id, Inventory.location_id)))

    def list_transactions(self, *, material_id: str | None = None) -> list[InventoryTransaction]:
        with self.session_factory() as s:
            query = select(InventoryTransaction).order_by(InventoryTransaction.occurred_at.desc())
            if material_id: query = query.where(InventoryTransaction.material_id == material_id)
            return list(s.scalars(query))

    @staticmethod
    def _add(s: Session, entity):
        s.add(entity); s.flush(); return entity
    @staticmethod
    def _get(s: Session, model, entity_id: str):
        entity = s.get(model, entity_id)
        if entity is None: raise InventoryError(f"{model.__name__} not found: {entity_id}")
        return entity
    def _balance(self, s: Session, material_id: str, location_id: str, lot_id: str | None) -> Inventory:
        balance = s.scalar(select(Inventory).where(Inventory.material_id == material_id, Inventory.location_id == location_id, Inventory.lot_id == lot_id))
        if balance is None:
            balance = Inventory(material_id=material_id, location_id=location_id, lot_id=lot_id, on_hand=Decimal("0"), reserved=Decimal("0")); s.add(balance); s.flush()
        return balance
    def _validate_stock_identity(self, s: Session, material_id: str, location_id: str, lot_id: str | None):
        material = self._get(s, MaterialDefinition, material_id)
        self._get(s, WarehouseLocation, location_id)
        lot = self._get(s, MaterialLot, lot_id) if lot_id else None
        if material.tracking_mode != TrackingMode.NONE and lot is None: raise InventoryError("lot is required for this material")
        if material.tracking_mode == TrackingMode.NONE and lot is not None: raise InventoryError("lot is not allowed for untracked material")
        if lot and lot.material_id != material_id: raise InventoryError("lot does not belong to material")
        return material, lot
    @staticmethod
    def _validate_serials(material: MaterialDefinition, amount: Decimal, serials: Sequence[str]) -> None:
        if material.tracking_mode == TrackingMode.UNIT and (amount != amount.to_integral_value() or len(serials) != int(amount)):
            raise InventoryError("unit-tracked material requires one serial number per whole unit")
        if material.tracking_mode != TrackingMode.UNIT and serials: raise InventoryError("serial numbers are only valid for unit-tracked material")
    def _receive_units(self, s: Session, lot: MaterialLot | None, location_id: str, serials: Sequence[str]) -> None:
        for serial in serials:
            serial = self._clean(serial, "serial number")
            unit = s.scalar(select(MaterialUnit).where(MaterialUnit.serial_number == serial))
            if unit is not None: raise InventoryError(f"serial number already exists: {serial}")
            s.add(MaterialUnit(lot_id=lot.id, serial_number=serial, location_id=location_id))
    def _remove_units(self, s: Session, lot: MaterialLot | None, location_id: str, serials: Sequence[str], *, consumed: bool) -> None:
        for serial in serials:
            unit = s.scalar(select(MaterialUnit).where(MaterialUnit.serial_number == serial))
            if unit is None or unit.lot_id != lot.id: raise InventoryError(f"unit not available at location: {serial}")
            if unit.consumed: raise InventoryError(f"material unit already consumed: {serial}")
            if unit.location_id != location_id: raise InventoryError(f"unit not available at location: {serial}")
            unit.location_id = None
            unit.consumed = consumed
    def _move_units(self, s: Session, lot: MaterialLot | None, source_id: str, destination_id: str, serials: Sequence[str]) -> None:
        for serial in serials:
            unit = s.scalar(select(MaterialUnit).where(MaterialUnit.serial_number == serial))
            if unit is None or unit.lot_id != lot.id or unit.location_id != source_id or unit.consumed: raise InventoryError(f"unit not available at source: {serial}")
            unit.location_id = destination_id
    def _transaction(self, s: Session, kind: TransactionType, material_id: str, amount: Decimal, *, lot_id: str | None = None, source: str | None = None, destination: str | None = None, reference: str | None = None, note: str | None = None) -> InventoryTransaction:
        return self._add(s, InventoryTransaction(transaction_type=kind, material_id=material_id, lot_id=lot_id, quantity=amount, source_location_id=source, destination_location_id=destination, reference=reference, note=note))
