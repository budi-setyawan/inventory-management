"""NiceGUI application for the Inventory Management System."""
from nicegui import ui

from inventory_management import InventoryError, InventoryService, TrackingMode, create_session_factory
from settings import settings


def create_application(database_url: str | None = None) -> InventoryService:
    return InventoryService(create_session_factory(database_url or settings.database_url))


def build_ui(service: InventoryService) -> None:
    @ui.page('/')
    def dashboard() -> None:
        ui.label('Inventory Management System').classes('text-2xl font-bold')
        ui.label('Fiber Manufacturing Suite')
        rows = [{'material_id': item.material_id, 'location_id': item.location_id, 'lot_id': item.lot_id or '-', 'on_hand': str(item.on_hand), 'reserved': str(item.reserved), 'available': str(item.available)} for item in service.list_inventory()]
        ui.table(columns=[{'name': key, 'label': key.replace('_', ' ').title(), 'field': key} for key in ('material_id', 'location_id', 'lot_id', 'on_hand', 'reserved', 'available')], rows=rows, row_key='location_id')

    @ui.page('/materials')
    def materials() -> None:
        ui.label('Create Material').classes('text-xl font-bold')
        code, name, uom = ui.input('Code'), ui.input('Name'), ui.input('Unit of measure')
        tracking = ui.select({mode.value: mode.value.title() for mode in TrackingMode}, value=TrackingMode.LOT.value, label='Tracking')
        def create() -> None:
            try:
                service.create_material(code.value, name.value, uom.value, tracking_mode=tracking.value)
                ui.notify('Material created', type='positive')
            except InventoryError as exc: ui.notify(str(exc), type='negative')
        ui.button('Save material', on_click=create)

    @ui.page('/movements')
    def movements() -> None:
        ui.label('Inventory Movements').classes('text-xl font-bold')
        rows = [{'type': tx.transaction_type.value, 'material': tx.material_id, 'lot': tx.lot_id or '-', 'quantity': str(tx.quantity), 'source': tx.source_location_id or '-', 'destination': tx.destination_location_id or '-', 'reference': tx.reference or '', 'occurred_at': tx.occurred_at.isoformat()} for tx in service.list_transactions()]
        ui.table(columns=[{'name': key, 'label': key.replace('_', ' ').title(), 'field': key} for key in ('type', 'material', 'lot', 'quantity', 'source', 'destination', 'reference', 'occurred_at')], rows=rows, row_key='occurred_at')


if __name__ in {'__main__', '__mp_main__'}:
    application = create_application()
    build_ui(application)
    ui.run(title='Inventory Management System')
