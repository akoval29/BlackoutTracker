"""Qt worker for schedule requests outside the UI thread."""
from PySide6.QtCore import QThread, Signal
from blackout_tracker.power.regions import DEFAULT_REGION
from blackout_tracker.power.schedule import fetch_schedule


class ScheduleFetchWorker(QThread):
    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, group, region=DEFAULT_REGION, operator=None):
        super().__init__()
        self.group, self.region, self.operator = group, region, operator

    def run(self):
        try:
            self.ready.emit(fetch_schedule(self.group, self.region, self.operator))
        except Exception as exc:
            self.failed.emit(str(exc))

