# Inventory Management System

An inventory system for a fiber manufacturing suite, implemented with Python,
NiceGUI, SQLAlchemy, SQLite for development, and any SQLAlchemy-supported
PostgreSQL URL in production.

## Run

```bash
uv sync --all-groups
uv run python app.py
```

Set `IMS_DATABASE_URL` to select a database; the default is `sqlite:///inventory.db`.

## Rules enforced

- Stock is tracked by material, warehouse location, and optionally lot.
- Each successful receive, issue, transfer, reserve, release, consume, or
  produce operation writes an inventory transaction.
- On-hand and available stock cannot go below zero.
- Serialised material units belong to a lot and cannot be consumed twice.
- Produced serialised units are created in the destination inventory location.
