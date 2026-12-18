"""Queue and positioning of notification cards."""
from collections import deque
from PySide6.QtCore import QTimer, QObject, QRect
from PySide6.QtWidgets import QApplication
from blackout_tracker.core.settings import normalize_toasts, TOAST_TYPES, TOAST_POSITIONS
from blackout_tracker.platform_windows.topmost import TOPMOST_CHECK_INTERVAL_MS
from blackout_tracker.ui.widgets.toast_card import ToastCard


class EventToast(QObject):
    GAP = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pending = deque()
        self.active = []
        self.preferences = normalize_toasts(None)
        self.notifications_enabled = True
        self.topmost = True
        self.position = 'bottom-right'
        self.topmost_timer = QTimer(self)
        self.topmost_timer.setInterval(TOPMOST_CHECK_INTERVAL_MS)
        self.topmost_timer.timeout.connect(self.check_topmost)
        self._screen = QApplication.primaryScreen()
        if self._screen:
            self._screen.availableGeometryChanged.connect(self.relayout)
        QApplication.instance().aboutToQuit.connect(self.stop)
        if parent is not None:
            # Top-level cards outlive their manager unless stopped before Qt deletes its timers.
            parent.destroyed.connect(self.stop)

    def area(self):
        screen = QApplication.primaryScreen()
        return screen.availableGeometry() if screen else QRect(0, 0, 800, 600)

    def check_topmost(self):
        if self.topmost:
            for card in self.active:
                card.check_topmost()

    @staticmethod
    def event_kind(event):
        if event.get('toast_kind') in TOAST_TYPES:
            return event['toast_kind']
        if event.get('title') == 'Повернення до планового графіка':
            return 'schedule_resumed'
        return ('emergency' if any((event.get(key) or {}).get('status') == 'emergency'
                                  for key in ('before', 'after')) else 'schedule')

    def allowed(self, event):
        return event.get('preview', False) or (self.notifications_enabled and
                                               self.preferences[self.event_kind(event)]['enabled'])

    def configure(self, preferences):
        self.notifications_enabled = preferences.get('toasts_enabled', True)
        self.topmost = preferences.get('toast_topmost', True)
        position = preferences.get('toast_position', 'bottom-right')
        self.position = position if position in TOAST_POSITIONS else 'bottom-right'
        self.preferences = normalize_toasts(preferences.get('toasts'))
        self.pending = deque(event for event in self.pending if self.allowed(event))
        for card in self.active:
            card.set_topmost(self.topmost)
            if not self.allowed(card.current_event):
                card.show_next()
        self.relayout()

    def enqueue(self, events):
        urgent = []
        for event in events:
            if self.allowed(event):
                if self.event_kind(event) in ('air_raid', 'alert_level', 'alert_threats'):
                    urgent.append(event)
                else:
                    self.pending.append(event)
        self.pending.extendleft(reversed(urgent))
        self.fill_slots()

    def fill_slots(self):
        while self.pending:
            card = ToastCard(self, self.pending[0])
            used = sum(item.height() + self.GAP for item in self.active)
            if self.active and used + card.height() > self.area().height() - 24:
                card.deleteLater()
                break
            self.pending.popleft()
            self.active.append(card)
            card.set_topmost(self.topmost)
            self.relayout()
            card.present()
        if self.active and not self.topmost_timer.isActive():
            self.topmost_timer.start()

    def relayout(self, *_):
        area = self.area()
        bottom = self.position.startswith('bottom')
        y = area.bottom() - 11 if bottom else area.top() + 12
        for card in self.active:
            if bottom:
                y -= card.height()
            card.place(y)
            y += -(self.GAP) if bottom else card.height() + self.GAP

    def remove(self, card):
        if card not in self.active:
            return
        self.active.remove(card)
        card.stop()
        card.deleteLater()
        self.relayout()
        self.fill_slots()
        if not self.active:
            self.topmost_timer.stop()

    def preview(self, kind):
        from blackout_tracker.services.text_notifications import MESSAGE_TOASTS
        samples = {value[0]: (value[1], value[2]) for value in MESSAGE_TOASTS.values()}
        samples.update({
            'outage_5': ('До відключення за графіком залишилося до 5 хвилин', 'Черга 6.1. Збережіть роботу перед плановим відключенням.'),
            'schedule_resumed': ('Повернення до планового графіка', 'Екстрені відключення скасовано за даними джерела. Знову діє плановий розклад.'),
            'alert_level': ('Рівень загрози змінено: червоний', 'Для вибраної території отримано оновлений рівень загрози.'),
            'alert_threats': ('Нові загрози для вибраної території', 'Загроза безпілотників'),
            'app_update': ('Доступна нова версія BT', 'Перегляньте зміни у вкладці «Оновлення».'),
        })
        title, description = samples.get(kind, (TOAST_TYPES[kind], 'Тестове повідомлення · Це лише приклад оформлення.'))
        self.enqueue([{'toast_kind': kind, 'preview': True,
                       'title': title, 'description': description}])

    def stop(self):
        self.topmost_timer.stop()
        self.pending.clear()
        for card in self.active:
            card.stop()
            card.deleteLater()
        self.active.clear()
