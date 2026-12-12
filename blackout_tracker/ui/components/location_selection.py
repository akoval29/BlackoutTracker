"""The same territory choices for onboarding and settings."""
from blackout_tracker.alerts.locations import children

LOCATION_LABELS = ('Область / місто', 'Район', 'Громада')


def fill_location_selector(selector, depth, parent=None, selected=None):
    blocked = selector.blockSignals(True)
    try:
        selector.clear()
        selector.addItem('Не обрано' if depth == 0 else 'Не уточнювати', None)
        rows = children(parent) if depth == 0 or parent else []
        for row in rows:
            selector.addItem(row['name'], row['uid'])
        selector.setCurrentIndex(max(0, selector.findData(selected)))
        selector.setEnabled(depth == 0 or bool(rows))
        selector.setToolTip(selector.currentText())
    finally:
        selector.blockSignals(blocked)


def selected_location(selectors):
    return next((s.currentData() for s in reversed(selectors) if s.currentData()), None)
