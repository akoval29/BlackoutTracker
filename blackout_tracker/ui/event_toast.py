"""Independent toast cards, stacked within the available desktop area."""
from blackout_tracker.ui.styled_button import StyledButton as QPushButton
from collections import deque
from PySide6.QtCore import Qt, QTimer, QObject, QRect
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QApplication
from blackout_tracker.event_journal import event_summary
from blackout_tracker.resources import load_app_icon
from blackout_tracker.ui.panel_animation import create_panel_animation
from blackout_tracker.settings import normalize_toasts, TOAST_TYPES, TOAST_POSITIONS
from blackout_tracker.windows_topmost import restore_topmost, TOPMOST_CHECK_INTERVAL_MS


class ToastCard(QWidget):
    DISPLAY_MS = 6000

    def __init__(self, manager, event):
        # An owned Windows tool inherits its owner's topmost status. Keep the
        # toast independent so its preference also works above a topmost main window.
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName('toastCanvas')
        self.setStyleSheet('#toastCanvas { background: transparent; }')
        self.manager = manager
        self.target_x = 0
        self.start_x = 0
        self.shift = create_panel_animation(self, lambda y: self.move(self.x(), round(y)))
        self.current_event = None
        self.state = 'hidden'
        self.reveal = 0.0
        self.hovered = False
        self.remaining_ms = None
        self.card = QFrame(self)
        self.card.setObjectName('toastCard')
        self.body = QVBoxLayout(self.card)
        self.body.setContentsMargins(18, 12, 16, 16)
        self.body.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.logo = QLabel()
        self.logo.setFixedSize(22, 22)
        self.logo.setPixmap(load_app_icon().pixmap(22, 22))
        self.logo.setAccessibleName('BlackoutTracker')
        self.logo.setStyleSheet('background: transparent;')
        row.addWidget(self.logo)
        self.category = QLabel()
        row.addWidget(self.category)
        row.addStretch()
        self.close_button = QPushButton('×')
        self.close_button.setFlat(True)
        self.close_button.setAccessibleName('Закрити повідомлення')
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.setFixedSize(26, 26)
        self.close_button.setStyleSheet(
            'QPushButton { background: transparent; color: #b8c8db; border: none; '
            'border-radius: 6px; padding: 0; font-size: 20px; }'
            'QPushButton:hover { background: #425570; color: #ffffff; }')
        self.close_button.clicked.connect(self.show_next)
        row.addWidget(self.close_button)
        self.body.addLayout(row)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.title.setStyleSheet('background: transparent; color: #f2f6fc; font-size: 16px; font-weight: 600;')
        self.body.addWidget(self.title)
        self.description = QLabel()
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.description.setWordWrap(True)
        self.description.setStyleSheet('background: transparent; color: #c0ccdc; font-size: 12px;')
        self.body.addWidget(self.description)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(self.DISPLAY_MS)
        self.timer.timeout.connect(self.show_next)
        self.animation = create_panel_animation(self, self.animate_reveal)
        self.animation.setDuration(320)
        self.animation.finished.connect(self.finish_animation)

        self.current_event = event
        kind = manager.event_kind(event)
        self.timer.setInterval(manager.preferences[kind]['seconds'] * 1000)
        emergency = (event.get('after') or {}).get('status') == 'emergency'
        accent = '#ffbd78' if emergency or kind in ('emergency', 'air_raid') else '#86e9cf'
        category = {'schedule': 'ГРАФІК ВІДКЛЮЧЕНЬ', 'emergency': 'ЕКСТРЕНІ ВІДКЛЮЧЕННЯ',
                    'air_raid': 'ПОВІТРЯНА ТРИВОГА', 'all_clear': 'ВІДБІЙ ТРИВОГИ',
                    'network': 'ІНТЕРНЕТ-З’ЄДНАННЯ'}[kind]
        self.category.setText(('ПРИКЛАД · ' if event.get('preview') else '') + category)
        self.category.setStyleSheet(f'background: transparent; color: {accent}; font-size: 11px; font-weight: 600;')
        self.card.setStyleSheet(
            '#toastCard { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #304158,stop:1 #202b3b); '
            f'border: 1px solid #526985; border-left: 3px solid {accent}; border-radius: 12px; }}')
        self.title.setText(event['title'])
        self.description.setText(event['description'] if 'description' in event else event_summary(event))
        area = manager.area()
        width = min(380, max(1, area.width() - 24))
        self.card.ensurePolished()
        self.card.setFixedWidth(width)
        height = max(self.body.minimumSize().height(), self.body.heightForWidth(width))
        self.card.setFixedHeight(min(height, max(1, area.height() - 24)))
        self.setFixedHeight(self.card.height())

    def place(self, y, animate=True):
        area = self.manager.area()
        position = self.manager.position
        width = self.card.width()
        if position.endswith('left'):
            x = area.left()
            canvas_width = width + 12
            self.target_x, self.start_x = 12, -width
        else:
            x = (area.center().x() - width // 2 if position.endswith('center')
                 else area.right() - width - 11)
            canvas_width = area.right() - x + 1
            self.target_x, self.start_x = 0, canvas_width
        self.setFixedWidth(canvas_width)
        self.shift.stop()
        if animate and self.isVisible():
            old_y = self.y()
            self.move(x, old_y)
            self.shift.setStartValue(old_y)
            self.shift.setEndValue(y)
            self.shift.start()
        else:
            self.move(x, y)
        self.animate_reveal(self.reveal)

    def present(self):
        self.state = 'entering'
        self.show()
        self.check_topmost()
        self.animate_reveal(0.0)
        self.animate_to(1.0)

    def set_topmost(self, enabled):
        visible = self.isVisible()
        geometry = self.geometry()
        if bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) == enabled:
            self.check_topmost()
            return
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
        if visible:
            self.show()
            self.setGeometry(geometry)
            self.check_topmost()

    def check_topmost(self):
        if self.isVisible() and self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint:
            restore_topmost(int(self.winId()))

    def animate_to(self, target):
        self.animation.stop()
        self.animation.setStartValue(self.reveal)
        self.animation.setEndValue(target)
        self.animation.start()

    def animate_reveal(self, progress):
        self.reveal = progress
        x = round(self.start_x + (self.target_x - self.start_x) * progress)
        self.card.move(x, 0)
        # Restrict native input/painting to the visible card, including with
        # adjacent monitors. The rest of the animation canvas stays click-through.
        visible = self.card.geometry().intersected(self.rect())
        self.setMask(QRegion(visible if not visible.isEmpty() else QRect(-1, -1, 1, 1)))

    def enterEvent(self, event):
        self.hovered = True
        if self.state == 'visible' and self.timer.isActive():
            self.remaining_ms = max(1, self.timer.remainingTime())
            self.timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        if self.state == 'visible' and self.remaining_ms is not None:
            self.timer.start(self.remaining_ms)
            self.remaining_ms = None
        super().leaveEvent(event)

    def show_next(self):
        if self.state in ('hidden', 'leaving'):
            return
        self.timer.stop()
        self.state = 'leaving'
        self.animate_to(0.0)

    def finish_animation(self):
        if self.state == 'entering':
            self.state = 'visible'
            if self.hovered:
                self.remaining_ms = self.timer.interval()
            else:
                self.timer.start()
        elif self.state == 'leaving':
            self.hide()
            self.state = 'hidden'
            self.manager.remove(self)

    def stop(self):
        self.timer.stop()
        self.animation.stop()
        self.shift.stop()
        self.state = 'hidden'
        self.current_event = None
        self.hide()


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
        self.pending.extend(event for event in events if self.allowed(event))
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
        self.enqueue([{'toast_kind': kind, 'preview': True,
                       'title': TOAST_TYPES[kind],
                       'description': 'Тестове повідомлення · Це лише приклад оформлення.'}])

    def stop(self):
        self.topmost_timer.stop()
        self.pending.clear()
        for card in self.active:
            card.stop()
            card.deleteLater()
        self.active.clear()
