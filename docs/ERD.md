# Entity Relationship Model

```text
MaterialCategory 1 ── * MaterialDefinition 1 ── * MaterialLot 1 ── * MaterialUnit
Warehouse        1 ── * WarehouseLocation

Inventory: material definition + warehouse location + optional material lot
InventoryTransaction: movement audit record referencing material, optional lot,
and optional source/destination warehouse locations
```

`Inventory` has a unique balance per material/location/lot and stores
`on_hand` and `reserved` quantities. Database constraints ensure both are
non-negative and that reservations never exceed stock on hand.
