from blackout_tracker.ui.theme import MAIN_CARD_DIVIDER_STYLE
from blackout_tracker.ui.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.panel_animation import create_panel_animation, arrange_reveal
from blackout_tracker.event_journal import EventJournal
from blackout_tracker.ui.event_journal_panel import EventJournalPanel
from blackout_tracker.ui.event_toast import EventToast
import json
import os
from blackout_tracker.air_alerts import AirAlertsState, display_state
from blackout_tracker.air_alert_audio import AirAlertAudio
from blackout_tracker.sound_events import AirDataSounds, startup_messages, mode_message
from blackout_tracker.air_alerts_client import AirAlertsClient, DEFAULT_ENDPOINT
from blackout_tracker.ui.compact_air_alert import CompactAirAlert
from blackout_tracker.locations import LOCATIONS
import sys
import time
from blackout_tracker.schedule import emergency_widget_state
from datetime import datetime
from PySide6.QtCore import Qt, QTimer, QRect, QPoint, QEvent
from PySide6.QtWidgets import QStackedWidget, QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSystemTrayIcon, QMenu, QFrame, QScrollArea, QSizePolicy, QLayout, QAbstractButton, QAbstractSlider, QAbstractSpinBox
from blackout_tracker.settings import load_settings, SOUND_MESSAGES
from blackout_tracker.notifications import AlertState, ScheduleSounds
from blackout_tracker.ui.schedule_chart import ScheduleChart
from blackout_tracker.ui.side_selector import SideSelector
from blackout_tracker.ui.outside_click_monitor import OutsideClickMonitor
from blackout_tracker.regions import DEFAULT_REGION, REGIONS
from blackout_tracker.schedule import KYIV_TIMEZONE, get_schedule_state, is_schedule_fresh, parse_timestamp, widget_color
from blackout_tracker.resources import load_app_icon
from blackout_tracker.storage import save_json_atomic
from blackout_tracker.ui.settings_panel import SettingsPanel
from blackout_tracker.audio import play_warning, play_message, get_player
from blackout_tracker.ui.countdown_widget import CountdownWidget
from blackout_tracker.ui.taskbar_timer import TaskbarTimer
from blackout_tracker.schedule_worker import ScheduleFetchWorker
from blackout_tracker.refresh_policy import SCHEDULE_REFRESH_MINUTES, SCHEDULE_REQUEST_COOLDOWN_SECONDS
import math


class MainWindow(QMainWindow):
    def __init__(self, folder, group):
        super().__init__()
        self.folder, self.group = folder, group
        self.preferences = load_settings(folder / 'settings.json', group)
        self.region = self.preferences['region']
        self.group = self.preferences['group']
        self.event_journal = EventJournal(folder / 'events.json')
        self.event_toast = EventToast(self)
        self.event_toast.configure(self.preferences)
        self.alerts = AlertState()
        self.schedule_sounds = ScheduleSounds()
        self.schedule_checked = False
        self.overlay = CountdownWidget()
        self.taskbar_timer = TaskbarTimer(self)
        self.audio_active = False
        self.overlay.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.preferences['overlay_topmost'])
        self.overlay.dismissed.connect(self.dismiss_overlay)
        self.overlay.activated.connect(self.toggle_from_overlay)
        self.overlay.dragged.connect(self.save_overlay_coordinates)
        self.widget_manually_enabled = self.preferences['overlay_enabled']
        self.schedule = None
        self.schedule_worker = None
        self.schedule_next_request_at = 0
        self.offline = False
        self.quitting = False
        self.hiding_to_tray = False
        self.setWindowTitle('BlackoutTracker')
        self.setWindowIcon(load_app_icon())
        self.expanded = False
        self.settings_open = False
        self.pending_drawer_page = None
        self.drawer_width = 360
        self.panel_height = 240.0
        self.drawer_reveal = 0.0
        self.panel_animation = create_panel_animation(self, self.animate_panels)
        self.panel_animation.finished.connect(self.finish_tray_animation)
        self.panel_animation.finished.connect(self.finish_drawer_switch)
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.container = QWidget()
        self.container.setObjectName('shell')
        self.container.setStyleSheet('#shell { background: transparent; }')
        self.setCentralWidget(self.container)
        self.main_panel = root = QWidget(self.container)
        root.setObjectName('mainPanel')
        root.setStyleSheet('#mainPanel { background: #202b3b; border-top-left-radius: 14px; }')
        self.main_corner_rounded = True
        self.drawer_clip = QWidget(self.container)
        self.drawer_clip.setObjectName('drawerClip')
        self.drawer_clip.setStyleSheet('#drawerClip { background: transparent; }')
        self.settings_panel = SettingsPanel(self.preferences)
        from blackout_tracker.bug_report import collect_diagnostics
        self.settings_panel.bug_report.collector = lambda: collect_diagnostics(self)
        self.settings_panel.toast_preview_requested.connect(self.event_toast.preview)
        self.settings_panel.setObjectName('settingsPanel')
        self.settings_panel.setStyleSheet('#settingsPanel { background: #2b394c; } QCheckBox { background: transparent; }')
        self.drawer_pages = QStackedWidget(self.drawer_clip)
        self.drawer_pages.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.settings_scroll = QScrollArea()
        self.settings_scroll.setWidgetResizable(True)
        self.settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.settings_scroll.setWidget(self.settings_panel)
        self.journal_panel = EventJournalPanel()
        self.journal_panel.clear_requested.connect(self.clear_journal)
        self.journal_panel.setObjectName('journalPanel')
        self.journal_panel.setStyleSheet('#journalPanel { background: #2b394c; }')
        self.drawer_pages.setObjectName('drawerPages')
        self.drawer_pages.setStyleSheet('#drawerPages { background: #2b394c; }')
        self.settings_scroll.viewport().setObjectName('drawerViewport')
        self.settings_scroll.viewport().setStyleSheet('#drawerViewport { background: #2b394c; }')
        self.drawer_pages.addWidget(self.settings_scroll)
        self.drawer_pages.addWidget(self.journal_panel)
        self.settings_panel.saved.connect(self.apply_settings)
        self.settings_panel.position_requested.connect(self.select_overlay_preset)
        self.settings_panel.widget_toggle.clicked.connect(self.toggle_overlay)
        self.drawer_clip.hide()
        layout = QVBoxLayout(root)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        header = QHBoxLayout()
        header.setSpacing(4)
        logo = QLabel()
        logo.setFixedSize(24, 24)
        logo.setPixmap(load_app_icon().pixmap(24, 24))
        logo.setAccessibleName('Іконка BlackoutTracker')
        header.addWidget(logo)
        title = QLabel('BlackoutTracker')
        title.setStyleSheet('font-size: 16px; font-weight: 700;')
        header.addWidget(title)
        header.addStretch()
        self.widget_button = QPushButton('Віджет: викл')
        self.widget_button.setStyleSheet('font-size: 12px; padding: 9px 7px;')
        self.widget_button.clicked.connect(self.toggle_overlay)
        header.addWidget(self.widget_button)
        hide = QPushButton('×')
        hide.setAccessibleName('Сховати у трей')
        hide.setToolTip('Сховати у трей')
        hide.setFixedWidth(32)
        hide.setStyleSheet('padding: 9px 4px;')
        hide.clicked.connect(self.hide_to_tray)
        header.addWidget(hide)
        layout.addLayout(header)
        self.subtitle = QLabel()
        self.subtitle.setObjectName('muted')
        self.status_card = card = QFrame()
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        card.setObjectName('card')
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        cardlayout = QVBoxLayout(card)
        cardlayout.setContentsMargins(12, 8, 12, 8)
        cardlayout.setSpacing(6)
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cardlayout.addWidget(self.subtitle)
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(MAIN_CARD_DIVIDER_STYLE)
        cardlayout.addWidget(divider)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.countdown = QLabel('∞')
        self.countdown.setStyleSheet('font-size: 40px; font-weight: 650;')
        self.target = QLabel()
        self.target.setObjectName('muted')
        for label in (self.status, self.countdown, self.target):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cardlayout.addWidget(label)
        layout.addWidget(card)
        self.compact_air_alert = CompactAirAlert()
        layout.addWidget(self.compact_air_alert)
        self.app_update_card = QFrame()
        self.app_update_card.setObjectName('appUpdateCard')
        self.app_update_card.setStyleSheet('#appUpdateCard { background: #283e49; border: 1px solid #65d9bf; border-radius: 10px; }')
        update_layout = QVBoxLayout(self.app_update_card)
        update_layout.setContentsMargins(12, 10, 12, 10)
        update_layout.setSpacing(7)
        self.app_update_title = QLabel()
        self.app_update_title.setStyleSheet('color: #a2f5de; font-size: 13px; font-weight: 600;')
        update_layout.addWidget(self.app_update_title)
        self.app_update_button = QPushButton('Оновити й перезапустити')
        self.app_update_button.setMinimumHeight(40)
        self.app_update_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.app_update_button.setStyleSheet('QPushButton { background: #79e5c9; color: #142f31; border: 1px solid #a5f5e1; border-radius: 7px; font-size: 14px; font-weight: 700; padding: 9px; } QPushButton:hover { background: #a0f2dc; } QPushButton:disabled { background: #3e665f; color: #d7eee8; border-color: #66958b; }')
        update_layout.addWidget(self.app_update_button)
        self.app_update_note = QLabel('Ваші налаштування збережуться')
        self.app_update_note.setWordWrap(True)
        self.app_update_note.setStyleSheet('color: #b9d3d0; font-size: 11px;')
        update_layout.addWidget(self.app_update_note)
        layout.addWidget(self.app_update_card)
        self.app_update_card.hide()
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet('color: #f6ad55; font-size: 12px;')
        layout.addWidget(self.warning)
        self.details = QScrollArea()
        self.details.setWidgetResizable(True)
        self.details.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.details.setFrameShape(QFrame.Shape.NoFrame)
        # The panel reveals this content by changing height, without scrollbars.
        self.details.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.details.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        details_body = QWidget()
        details_layout = QVBoxLayout(details_body)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(12)
        details_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.details.setWidget(details_body)
        self.chart = ScheduleChart()
        details_layout.addWidget(self.chart)
        self.update_status_label = QLabel()
        self.update_status_label.setWordWrap(True)
        self.update_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.update_status_label.setObjectName('muted')
        details_layout.addWidget(self.update_status_label)
        row = QHBoxLayout()
        self.refresh_button = self.settings_panel.refresh_button
        self.refresh_button.clicked.connect(self.refresh)
        self.settings = QPushButton('Налаштування')
        self.settings.clicked.connect(self.configure)
        row.addWidget(self.settings)
        self.journal_button = QPushButton('Журнал подій')
        self.journal_button.clicked.connect(self.show_journal)
        row.addWidget(self.journal_button)
        details_layout.addLayout(row)
        footer = QLabel('Час за Києвом · План, не фактичний стан мережі')
        footer.setWordWrap(True)
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setObjectName('muted')
        footer.setStyleSheet('font-size: 12px;')
        details_layout.addWidget(footer)

        layout.addWidget(self.details, 1)
        self.details.hide()
        self.expand_button = QPushButton('Показати графік ↓')
        self.expand_button.setFlat(True)
        self.expand_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.expand_button.setStyleSheet(
            'QPushButton { background: transparent; color: #c0ccdc; font-size: 12px; '
            'font-family: "Segoe UI", "Segoe UI Symbol"; '
            'padding: 5px 7px; border: 1px solid transparent; border-radius: 6px; }'
            'QPushButton:hover { background: #2b394c; color: #f2f6fc; }'
            'QPushButton:pressed { background: #34465e; }'
            'QPushButton:focus { border-color: #7186a0; }')
        self.expand_button.clicked.connect(self.toggle_expanded)
        layout.addWidget(self.expand_button)
        self.tray = QSystemTrayIcon(load_app_icon(), self)
        menu = QMenu(self)
        menu.addAction('Відкрити графік', self.reveal)
        menu.addAction('Оновити', self.refresh)
        menu.addAction('Налаштування', self.configure)
        menu.addAction('Журнал подій', self.show_journal)
        menu.addSeparator()
        menu.addAction('Вийти', self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.activated)
        self.tray.show()
        self.load_cache()
        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self.tick)
        self.tick_timer.start(1000)
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.refresh_automatically)
        self.poll_timer.setInterval(SCHEDULE_REFRESH_MINUTES * 60_000)
        if self.preferences.get('auto_schedule_updates', True):
            self.poll_timer.start()
        self.audio_player = get_player()
        self.audio_player.activity_changed.connect(self.audio_activity_changed)
        self.audio_player.notification_changed.connect(self.tick)
        self.audio_active = self.audio_player.is_active
        self.overlay.set_audio_active(self.audio_active)
        self.air_state = AirAlertsState()
        self.air_audio = AirAlertAudio(self.audio_player)
        self.air_data_sounds = AirDataSounds()
        self.air_payload = None
        self.air_client = AirAlertsClient(os.environ.get('BT_AIR_ALERTS_URL', DEFAULT_ENDPOINT), self)
        self.air_client.received.connect(self.receive_air_alerts)
        self.air_client.select(self.preferences.get('alert_location_uid'))
        self.air_timer = QTimer(self)
        self.air_timer.timeout.connect(self.update_air_alerts)
        self.air_timer.start(1000)
        QApplication.instance().aboutToQuit.connect(self.air_client.stop)
        self.update_air_alerts()
        self.settings_panel.alert_update_button.clicked.connect(self.air_client.refresh_manually)
        self.settings_panel.alert_update_button.clicked.connect(self.update_refresh_controls)
        if self.preferences.get('auto_alert_updates', True):
            self.air_client.start()
        self.tick()
        self.dock_screen = QApplication.primaryScreen()
        self.dock_screen.availableGeometryChanged.connect(self.anchor)
        QApplication.instance().primaryScreenChanged.connect(self.screen_changed)
        self.anchor()
        self.outside_clicks = OutsideClickMonitor(self)
        self.outside_clicks.pressed.connect(self.outside_pressed)
        QApplication.instance().installEventFilter(self)
        QTimer.singleShot(0, self.refresh_automatically)

    def screen_changed(self, screen):
        self.dock_screen = screen
        if screen:
            screen.availableGeometryChanged.connect(self.anchor)
            self.anchor()

    def anchor(self, *_, animate=False):
        if self.hiding_to_tray:
            return
        screen = self.dock_screen or QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry()
        base = min(420, area.width())
        maximum_drawer_width = min(700, max(0, area.width() - base))
        self.drawer_width = maximum_drawer_width
        # Keep the native translucent canvas fixed: only child widgets animate.
        # This avoids Windows resize/compositor jitter and an end-of-motion snap.
        width = base + maximum_drawer_width
        height = area.height()
        self.panel_animation.stop()
        self.setGeometry(QRect(area.right() - width + 1,
                               area.bottom() - height + 1, width, height))
        self.main_start_height = self.panel_height
        self.main_end_height = min(self.content_height(base), height)
        self.drawer_start = self.drawer_reveal
        self.drawer_end = self.drawer_width if self.settings_open else 0
        if animate and self.isVisible():
            self.panel_animation.setStartValue(0.0)
            self.panel_animation.setEndValue(1.0)
            self.panel_animation.start()
        else:
            self.animate_panels(1.0)

    @staticmethod
    def layout_content_height(layout, width, replacements=None, excluded=()):
        """Measure natural content without scroll-area default size hints."""
        replacements = replacements or {}
        margins = layout.contentsMargins()
        inner_width = max(1, width - margins.left() - margins.right())
        heights = []
        for index in range(layout.count()):
            item = layout.itemAt(index)
            widget = item.widget()
            if item.spacerItem() or widget in excluded or (widget is not None and widget.isHidden()):
                continue
            if widget in replacements:
                height = replacements[widget]
            elif item.hasHeightForWidth():
                height = item.heightForWidth(inner_width)
            else:
                height = item.sizeHint().height()
            heights.append(max(0, height))
        return margins.top() + margins.bottom() + sum(heights) + max(0, len(heights) - 1) * layout.spacing()

    def content_height(self, width):
        details_width = max(1, width - 28)
        details_height = self.layout_content_height(self.details.widget().layout(), details_width)
        desired = self.layout_content_height(self.main_panel.layout(), width,
                                             {self.details: details_height},
                                             excluded=() if self.expanded else (self.details,))
        # Drawers inherit the main panel's height; their scrollable contents
        # must not change it when opening, switching pages, or adding events.
        return max(120, desired)

    def update_content_height(self):
        if not hasattr(self, 'main_end_height') or self.hiding_to_tray or self.quitting:
            return
        desired = min(self.content_height(min(420, self.width())), self.height())
        if abs(desired - self.main_end_height) > 1:
            self.anchor(animate=True)

    def show_app_update(self, version=None, *, busy=False, message=None):
        self.app_update_card.setVisible(bool(version))
        self.app_update_title.setText(f'Доступна нова версія {version}' if version else '')
        self.app_update_button.setEnabled(not busy)
        self.app_update_button.setText(message if busy and message else 'Оновити й перезапустити')
        self.app_update_note.setText(message if message and not busy else 'Ваші налаштування збережуться')
        self.update_content_height()

    def animate_panels(self, progress):
        self.panel_height = self.main_start_height + (self.main_end_height - self.main_start_height) * progress
        self.drawer_reveal = self.drawer_start + (self.drawer_end - self.drawer_start) * progress
        self.arrange_panels()
        if progress >= 1.0 and not self.expanded:
            self.details.hide()

    def arrange_panels(self):
        if not hasattr(self, 'main_panel'):
            return
        base = min(420, self.width())
        main_height = min(self.height(), round(self.panel_height))
        edge = self.width() - base
        self.main_panel.setGeometry(edge, self.height() - main_height, base, main_height)
        drawer_height = main_height
        visible = arrange_reveal(self.drawer_clip, self.drawer_pages, edge,
                                 self.height() - drawer_height, self.drawer_width,
                                 drawer_height, self.drawer_reveal)
        rounded = visible == 0
        if rounded != self.main_corner_rounded:
            self.main_corner_rounded = rounded
            self.main_panel.setStyleSheet(
                '#mainPanel { background: #202b3b; border-top-left-radius: '
                + ('14px' if rounded else '0px') + '; }')
        self.drawer_clip.setVisible(visible > 0)
        self.main_panel.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_panels()

    def toggle_expanded(self):
        if self.hiding_to_tray:
            return
        self.expanded = not self.expanded
        if not self.expanded:
            self.pending_drawer_page = None
            self.settings_open = False
        # Keep the contents in the shrinking viewport until the motion ends.
        # content_height measures the requested state independently of visibility.
        if self.expanded:
            self.details.show()
        self.expand_button.setText('Згорнути ↑' if self.expanded else 'Показати графік ↓')
        self.anchor(animate=True)

    def showEvent(self, event):
        super().showEvent(event)
        if self.taskbar_timer.changing:
            if hasattr(self, 'outside_clicks') and not self.isMinimized():
                self.outside_clicks.start()
            return
        if not self.expanded:
            self.panel_height = 0.0
            self.anchor(animate=True)
        else:
            self.anchor()
        if hasattr(self, 'outside_clicks'):
            self.outside_clicks.start()

    def hideEvent(self, event):
        if hasattr(self, 'outside_clicks'):
            self.outside_clicks.stop()
        super().hideEvent(event)

    def outside_pressed(self, point):
        if QApplication.activeModalWidget() is not None:
            return
        if not self.isVisible():
            return
        widgets = [self.main_panel]
        if self.overlay.isVisible():
            widgets.append(self.overlay)
        if self.drawer_clip.isVisible():
            widgets.append(self.drawer_clip)
        for selector in self.settings_panel.findChildren(SideSelector):
            if selector.menu.isVisible() and selector.menu.visible_geometry().contains(point):
                return
        if self.tray.contextMenu().isVisible():
            widgets.append(self.tray.contextMenu())
        for widget in widgets:
            if QRect(widget.mapToGlobal(QPoint()), widget.size()).contains(point):
                return
        # A taskbar window uses normal Windows activation/minimization.
        # Outside clicks only dismiss the tray-only popup mode.
        if not self.taskbar_timer.enabled:
            self.hide_to_tray()

    def changeEvent(self, event):
        super().changeEvent(event)
        taskbar = getattr(self, 'taskbar_timer', None)
        if (event.type() == QEvent.Type.WindowStateChange and taskbar
                and taskbar.enabled and not taskbar.changing
                and event.oldState() & Qt.WindowState.WindowMinimized
                and not self.isMinimized()):
            QTimer.singleShot(0, self.reveal_compact)

    def nativeEvent(self, event_type, message):
        taskbar = getattr(self, 'taskbar_timer', None)
        if (sys.platform == 'win32' and taskbar and taskbar.enabled
                and not taskbar.changing and not getattr(self, '_native_minimizing', False)):
            import ctypes
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0112:  # WM_SYSCOMMAND
                command = msg.wParam & 0xFFF0
                if command == 0xF020 and not self.isMinimized():  # SC_MINIMIZE
                    self.toggle_from_overlay()
                    return True, 0
                if command == 0xF120 and self.isMinimized():  # SC_RESTORE
                    self.panel_height = 0.0
                    self.drawer_reveal = 0.0
                    self.arrange_panels()
        return super().nativeEvent(event_type, message)

    def eventFilter(self, watched, event):
        if self.isVisible() and event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if isinstance(watched, QWidget) and (watched == self.status_card or self.status_card.isAncestorOf(watched)):
                control = watched
                while control != self.status_card:
                    if isinstance(control, (QAbstractButton, QComboBox, QAbstractSlider, QAbstractSpinBox)):
                        return False
                    control = control.parentWidget()
                self.toggle_expanded()
                return True
        return super().eventFilter(watched, event)

    def power_cache_name(self):
        import hashlib
        identity = repr((self.region, self.preferences.get('operator'), self.group)).encode('utf-8')
        return 'power-' + hashlib.sha256(identity).hexdigest()[:24] + '.json'

    def load_cache(self):
        self.schedule = None
        self.settings_panel.set_last_update('schedule', None)
        try:
            path = self.folder / self.power_cache_name()
            cached = json.loads(path.read_text(encoding='utf-8'))
            if cached['group'] == self.group and cached.get('region', DEFAULT_REGION) == self.region and cached.get('provider') == 'firebase-power' and cached.get('operator') == self.preferences.get('operator'):
                get_schedule_state(cached, datetime.now(KYIV_TIMEZONE))
                is_schedule_fresh(cached, datetime.now(KYIV_TIMEZONE))
                self.schedule = cached
                self.settings_panel.set_last_update('schedule', cached.get('checked'))
                self.offline = True
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def refresh_automatically(self):
        if self.preferences.get('auto_schedule_updates', True):
            self.refresh(automatic=True)

    def refresh(self, *, automatic=False):
        if self.schedule_worker is not None or (not automatic and time.monotonic() < self.schedule_next_request_at):
            return
        if not automatic:
            self.schedule_next_request_at = time.monotonic() + SCHEDULE_REQUEST_COOLDOWN_SECONDS
        self.refresh_button.setEnabled(False)
        self.settings_panel.set_refresh_status('loading')
        self.schedule_worker = ScheduleFetchWorker(self.group, self.region, self.preferences.get('operator'))
        self.schedule_worker.ready.connect(self.received)
        self.schedule_worker.failed.connect(self.failed)
        self.schedule_worker.finished.connect(self.finished)
        self.schedule_worker.start()
        self.update_refresh_controls()

    def received(self, schedule):
        if (schedule.get('region', DEFAULT_REGION), schedule['group'], schedule.get('operator')) != (self.region, self.group, self.preferences.get('operator')):
            return
        events = self.event_journal.observe(schedule, datetime.now(KYIV_TIMEZONE), self.schedule)
        self.journal_panel.refresh(self.event_journal)
        self.event_toast.enqueue(events)
        self.schedule, self.offline = schedule, False
        self.settings_panel.set_last_update('schedule', schedule.get('checked'))
        self.schedule_checked = True
        if is_schedule_fresh(schedule, datetime.now(KYIV_TIMEZONE)) and any(
                event['title'] == 'Змінено графік' for event in events):
            self.play_notification('power.schedule_changed')
        self.settings_panel.set_refresh_status('success')
        self.warning.setText(schedule.get('warning', ''))
        self.warning.setToolTip('')
        try:
            save_json_atomic(self.folder / self.power_cache_name(), schedule)
        except OSError:
            self.warning.setText('Графік отримано, але не вдалося зберегти локальну копію.')
        self.tick()

    def failed(self, message):
        if self.schedule_worker is not None and (self.schedule_worker.region, self.schedule_worker.group, self.schedule_worker.operator) != (self.region, self.group, self.preferences.get('operator')):
            return
        self.offline = True
        self.schedule_checked = True
        self.settings_panel.set_refresh_status('error')
        retry = (f'Повторимо через {SCHEDULE_REFRESH_MINUTES} хв.' if self.preferences.get('auto_schedule_updates', True)
                 else 'Автооновлення вимкнено. Спробуйте оновити вручну.')
        self.warning.setText('Немає оновлення. Показано збережений графік.' if self.schedule else f'Джерела недоступні. {retry}')
        self.warning.setToolTip(message)
        self.tick()

    def finished(self):
        old_selection = (self.schedule_worker.region, self.schedule_worker.group, self.schedule_worker.operator)
        self.schedule_worker.deleteLater()
        self.schedule_worker = None
        self.update_refresh_controls()
        if self.quitting:
            self.quit_app()
        elif old_selection != (self.region, self.group, self.preferences.get('operator')):
            self.refresh_automatically()

    def receive_air_alerts(self, payload):
        self.air_payload = payload
        self.update_air_alerts()
        self.update_refresh_controls()

    def update_refresh_controls(self):
        now = time.monotonic()
        for button, deadline, busy in (
            (self.refresh_button, self.schedule_next_request_at,
             self.schedule_worker is not None),
            (self.settings_panel.alert_update_button,
             max(self.air_client.retry_at, self.air_client.next_manual_request_at), self.air_client.reply is not None),
        ):
            remaining = max(0, math.ceil(deadline - now))
            button.setEnabled(not busy and not remaining)
            button.setText(f'Оновити через {remaining // 60}:{remaining % 60:02d}' if remaining else
                           'Оновлення…' if busy else 'Оновити зараз')

    def update_air_alerts(self):
        if self.air_state.uid != self.preferences.get('alert_location_uid'):
            self.settings_panel.set_last_update('alerts', None)
        self.air_state.select(self.preferences.get('alert_location_uid'))
        state = self.air_state.evaluate(self.air_payload)
        if state['status'] not in ('unavailable', 'unselected', 'stale') and state.get('updated'):
            self.settings_panel.set_last_update('alerts', state['updated'])
        displayed = display_state(state, self.preferences.get('auto_alert_updates', True))
        if state['status'] != 'unselected' and not self.air_client.endpoint and self.air_payload is None:
            state['text'] = 'Сервер тривог ще не підключено'
        text = displayed['text']
        if state.get('updated'):
            checked = datetime.fromisoformat(state['updated'].replace('Z', '+00:00')).astimezone(KYIV_TIMEZONE)
            text += '\nОновлено: ' + checked.strftime('%d.%m %H:%M:%S')
        if state.get('started_at'):
            started = datetime.fromisoformat(state['started_at'].replace('Z', '+00:00')).astimezone(KYIV_TIMEZONE)
            text += '\nПочаток: ' + started.strftime('%d.%m %H:%M')
        if state['status'] in ('stale', 'unavailable') and self.air_state.active:
            text += '\nОстанній підтверджений стан: тривога. Відбій не підтверджено.'
        self.settings_panel.location_note.setTextFormat(Qt.TextFormat.PlainText)
        self.settings_panel.location_note.setText(text)
        color = '#ffbd78' if state['status'] in ('active', 'partial', 'stale', 'unavailable') else '#c0ccdc'
        self.settings_panel.location_note.setStyleSheet(f'color: {color}; font-size: 12px;')
        location = LOCATIONS.get(self.preferences.get('alert_location_uid'), {}).get('name', '')
        self.compact_air_alert.present(
            displayed['status'], scope=self.preferences.get('alert_location_uid'),
            event=state.get('event'), last_active=self.air_state.active, updated=state.get('updated'),
            details=f'{location}\n{text}' if location else text)
        self.settings_panel.air_alert_card.present(displayed['status'], location, text)
        self.event_journal.observe_air(state, self.preferences.get('alert_location_uid'), datetime.now(KYIV_TIMEZONE))
        self.journal_panel.refresh(self.event_journal)
        if state['event']:
            title = 'Відбій повітряної тривоги' if state['event'] == 'all_clear' else state['text']
            self.event_toast.enqueue([{'toast_kind': state['event'], 'title': title, 'description': location + '\n' + text}])
        self.air_audio.update(state, self.preferences.get('alert_location_uid'), self.preferences)
        from blackout_tracker.audio import message_paths, fragment_pause_ms
        monitor = self.air_data_sounds
        before = (monitor.uid, monitor.mode)
        message = monitor.evaluate(state, self.preferences.get('alert_location_uid'), self.preferences.get('auto_alert_updates', True))
        scope = (monitor.uid, monitor.mode)
        if scope != before:
            self.audio_player.cancel_tag('air-data')
        key = next((k for k, v in SOUND_MESSAGES.items() if v == message), None)
        if message and self.preferences.get(key, False) and self.preferences['audio_language'] != 'none':
            language = self.preferences['audio_language']
            self.audio_player.enqueue(message_paths(message, language, enabled_fragments=self.preferences.get('audio_fragments')),
                                      tag='air-data', pause_ms=fragment_pause_ms(),
                                      guard=lambda: (monitor.uid, monitor.mode) == scope and self.preferences.get(key, False)
                                      and self.preferences['audio_language'] == language)

    def play_notification(self, message_id):
        key = next((key for key, value in SOUND_MESSAGES.items() if value == message_id), None)
        if key and self.preferences.get(key, False) and self.preferences['audio_language'] != 'none':
            play_message(message_id, self.preferences['audio_language'], enabled_fragments=self.preferences.get('audio_fragments'))

    def startup_audio(self):
        from blackout_tracker.version import VERSION
        try:
            messages = startup_messages(self.folder, VERSION)
        except OSError:
            return
        for message in messages:
            self.play_notification(message)

    def tick(self):
        self.update_refresh_controls()
        now = datetime.now(KYIV_TIMEZONE)
        label, target, color = get_schedule_state(self.schedule, now)
        if target is not None:
            color = widget_color(self.schedule, now)
        emergency = any(day['date'] == now.date().isoformat() and day['status'] == 'emergency'
                        for day in (self.schedule or {}).get('days', []))
        emergency_key = (self.region, self.group, now.date()) if emergency else None
        if emergency_key != getattr(self, '_emergency_key', None):
            self._emergency_key = emergency_key
            self._emergency_started = time.monotonic()
        stale = bool(self.schedule) and not is_schedule_fresh(self.schedule, now)
        if stale or self.offline:
            color = '#8190a8'
            label = 'Збережений графік · ' + label
        if stale:
            self.warning.setText('Дані застаріли. Розклад і відлік можуть бути неактуальними.')
        self.warning.setVisible(bool(self.warning.text()))
        self.subtitle.setText(f'{REGIONS.get(self.region, 'Графіки недоступні')}  /  Черга {self.group}')
        self.status.setText(label)
        if target:
            seconds = max(0, int(target.timestamp() - now.timestamp()))
            self.countdown.setText(f'{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}')
            self.target.setText(f'{target:%d.%m о %H:%M} · за графіком')
        else:
            self.countdown.setText('—' if emergency else '∞')
            self.target.setText('Час фактичного відновлення невідомий' if emergency else 'Очікуємо наступну відому подію')
        countdown_size = 40
        self.countdown.setStyleSheet(f'font-size: {countdown_size}px; font-weight: 650; color: {color};')
        self.tray.setToolTip(f'{REGIONS.get(self.region, 'Графіки недоступні')} · Черга {self.group}\n{label}\n{self.countdown.text()}')
        self.chart.set_schedule(self.schedule, now)
        if self.schedule:
            checked = parse_timestamp(self.schedule['checked']).astimezone(KYIV_TIMEZONE)
            updated = self.schedule.get('updated')
            detail = f' · графік від {parse_timestamp(updated).astimezone(KYIV_TIMEZONE):%d.%m %H:%M}' if updated else ''
            self.update_status_label.setText(f"Перевірено {checked:%d.%m %H:%M}{detail}")
        else:
            self.update_status_label.setText(f'Перевірка графіка кожні {SCHEDULE_REFRESH_MINUTES} хв' if self.preferences.get('auto_schedule_updates', True)
                                             else 'Автооновлення графіка вимкнено')
        QTimer.singleShot(0, self.update_content_height)
        if not self.quitting:
            if self.schedule_checked:
                for message in self.schedule_sounds.evaluate(self.schedule, now):
                    self.play_notification(message)
            notify_minutes = tuple(minutes for minutes in (5, 10) if self.preferences[f'notify_{minutes}_minutes'])
            visible, sound = self.alerts.evaluate(self.schedule, now, self.group, self.widget_manually_enabled, notify_minutes)
            display = self.preferences.get('overlay_display', 'widget')
            enabled = (visible and self.widget_manually_enabled) or self.audio_active
            widget_text = 'Екстрені' if emergency else self.countdown.text()
            widget_label = label
            widget_tint = widget_color(self.schedule, now)
            if emergency:
                widget_label, widget_text, widget_tint = emergency_widget_state(
                    self.schedule, now, time.monotonic() - self._emergency_started)
            if stale or self.offline:
                widget_tint = '#8190a8'
            self.taskbar_timer.present(widget_text, widget_tint,
                                       enabled and display in ('taskbar', 'both'))
            notification = self.audio_player.notification_text if self.audio_active else ''
            if notification:
                widget_text = notification
                widget_label = notification
            if enabled and display in ('widget', 'both'):
                self.overlay.present(widget_label, widget_text, widget_tint, self.preferences['overlay_position'], self.preferences.get('overlay_coordinates'), self.preferences.get('overlay_scale', 100), self.preferences.get('overlay_style', 'gradient'))
            else:
                self.overlay.hide()
            self.sync_widget_button()
            if sound is not None:
                play_warning(sound, self.preferences['audio_language'], enabled_fragments=self.preferences.get('audio_fragments'))

    def audio_activity_changed(self, active):
        if self.quitting:
            return
        self.audio_active = active
        self.overlay.set_audio_active(active)
        # Audio previews may temporarily reveal the widget without changing preferences.
        self.tick()

    def sync_widget_button(self):
        visible = self.overlay.isVisible() or self.taskbar_timer.enabled
        self.widget_button.setText('Віджет: вкл' if visible else 'Віджет: викл')
        self.widget_button.setToolTip('Приховати віджет' if visible else 'Показати віджет')
        self.settings_panel.widget_toggle.setChecked(visible)
        self.settings_panel.widget_toggle.setToolTip('Приховати віджет' if visible else 'Показати віджет')

    def save_overlay_coordinates(self, x, y):
        if self.set_overlay_enabled(True, overlay_coordinates=[x, y]):
            self.overlay.last_position = (self.preferences['overlay_position'], (x, y))
            self.settings_panel.load_overlay_position(self.preferences)

    def select_overlay_preset(self):
        if self.set_overlay_enabled(True, overlay_coordinates=None):
            self.alerts.dismissed = None
            self.tick()

    def set_overlay_enabled(self, enabled, **changes):
        updated = dict(self.preferences, overlay_enabled=enabled, **changes)
        try:
            save_json_atomic(self.folder / 'settings.json', updated)
        except OSError as exc:
            self.settings_panel.error.setText(f'Не вдалося зберегти: {exc}')
            self.settings_panel.error.show()
            return False
        self.preferences = updated
        self.widget_manually_enabled = enabled
        return True

    def dismiss_overlay(self):
        if not self.set_overlay_enabled(False):
            self.tick()
            return
        self.alerts.dismiss()
        self.taskbar_timer.present(self.countdown.text(), self.taskbar_timer.last_color or '#5ee0af', False)
        self.overlay.hide()
        self.sync_widget_button()

    def show_overlay(self):
        if not self.set_overlay_enabled(True):
            return
        self.alerts.dismissed = None
        self.tick()

    def toggle_overlay(self):
        if self.overlay.isVisible() or self.taskbar_timer.enabled:
            self.overlay.hide()
            self.dismiss_overlay()
        else:
            self.show_overlay()

    def configure(self):
        self.toggle_drawer_page(self.settings_scroll)

    def show_journal(self):
        self.toggle_drawer_page(self.journal_panel)

    def clear_journal(self):
        self.event_journal.clear()
        self.journal_panel.refresh(self.event_journal)

    def toggle_drawer_page(self, page):
        if self.hiding_to_tray:
            return
        if self.pending_drawer_page == page or (self.pending_drawer_page is None and
                self.settings_open and self.drawer_pages.currentWidget() == page):
            self.close_settings()
            return
        for selector in self.settings_panel.findChildren(SideSelector):
            selector.menu.dismiss(animated=False)
        self.pending_drawer_page = None
        if not self.isVisible():
            self.reveal()
        if self.drawer_reveal > 0 and self.drawer_pages.currentWidget() != page:
            self.pending_drawer_page = page
            self.settings_open = False
            self.anchor(animate=True)
        else:
            self.open_drawer_page(page)

    def open_drawer_page(self, page):
        if page == self.settings_scroll:
            self.settings_panel.load(self.preferences)
        else:
            self.journal_panel.refresh(self.event_journal)
        self.drawer_pages.setCurrentWidget(page)
        self.settings_open = True
        self.anchor(animate=True)

    def finish_drawer_switch(self):
        page = self.pending_drawer_page
        self.pending_drawer_page = None
        if page is not None and not self.hiding_to_tray and self.isVisible():
            self.open_drawer_page(page)

    def close_settings(self):
        self.pending_drawer_page = None
        self.settings_open = False
        self.anchor(animate=True)

    def apply_settings(self, updated):
        previous_preferences = self.preferences
        updated = dict(updated)
        updated['overlay_enabled'] = self.preferences['overlay_enabled']
        updated['overlay_coordinates'] = self.preferences.get('overlay_coordinates')
        if updated['overlay_position'] != self.preferences['overlay_position']:
            updated['overlay_enabled'] = True
            updated['overlay_coordinates'] = None
        try:
            save_json_atomic(self.folder / 'settings.json', updated)
        except OSError as exc:
            self.settings_panel.error.setText(f'Не вдалося зберегти: {exc}')
            self.settings_panel.error.show()
            return
        if updated['overlay_position'] != self.preferences['overlay_position']:
            self.widget_manually_enabled = True
            self.alerts.dismissed = None
        group_changed = (updated['region'], updated['group'], updated.get('operator')) != (self.region, self.group, self.preferences.get('operator'))
        self.settings_panel.error.clear()
        self.settings_panel.error.hide()
        if updated['overlay_topmost'] != self.preferences['overlay_topmost']:
            self.overlay.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, updated['overlay_topmost'])
        self.preferences = updated
        self.group = updated['group']
        self.event_toast.configure(updated)
        if not updated.get('auto_alert_updates', True):
            self.air_client.timer.stop()
        self.air_client.select(updated.get('alert_location_uid'))
        self.update_air_alerts()
        if updated.get('auto_alert_updates', True):
            if not self.air_client.timer.isActive():
                self.air_client.start()
        else:
            self.air_client.timer.stop()
        if updated['audio_language'] == 'none':
            self.audio_player.stop()
        confirmation = mode_message(previous_preferences, updated)
        if confirmation:
            play_message(*confirmation, enabled_fragments=updated.get('audio_fragments'))
        self.region = updated['region']
        if updated.get('auto_schedule_updates', True):
            if not self.poll_timer.isActive():
                self.poll_timer.start()
        else:
            self.poll_timer.stop()
        if group_changed:
            self.alerts = AlertState()
            self.schedule_sounds = ScheduleSounds()
            self.schedule_checked = False
            self.overlay.dismissed.disconnect()
            self.overlay.dismissed.connect(self.dismiss_overlay)
            self.offline = False
            self.warning.clear()
            self.load_cache()
        self.tick()
        if group_changed or (updated.get('auto_schedule_updates', True) and not previous_preferences.get('auto_schedule_updates', True)):
            self.refresh_automatically()

    def toggle_from_overlay(self):
        if self.isVisible() and not self.isMinimized() and not self.hiding_to_tray:
            if self.expanded:
                self.hide_to_tray()
            else:
                self.toggle_expanded()
                self.raise_()
                self.activateWindow()
        else:
            self.reveal_compact()

    def reveal_compact(self):
        self.panel_animation.stop()
        self.hiding_to_tray = False
        self.pending_drawer_page = None
        self.settings_open = False
        self.expanded = False
        self.details.hide()
        self.expand_button.setText('Показати графік ↓')
        self.drawer_reveal = 0.0
        for selector in self.settings_panel.findChildren(SideSelector):
            selector.menu.dismiss(animated=False)
        self.reveal()
        self.anchor(animate=True)

    def reveal(self):
        if self.hiding_to_tray:
            self.panel_animation.stop()
            self.hiding_to_tray = False
            self.anchor(animate=True)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.reveal()

    def hide_to_tray(self):
        if ((not self.taskbar_timer.enabled and not QSystemTrayIcon.isSystemTrayAvailable())
                or not self.isVisible() or self.isMinimized() or self.hiding_to_tray):
            return
        for selector in self.settings_panel.findChildren(SideSelector):
            selector.menu.dismiss(animated=False)
        self.panel_animation.stop()
        self.pending_drawer_page = None
        self.hiding_to_tray = True
        self.main_start_height = self.panel_height
        self.main_end_height = 0.0
        self.drawer_start = self.drawer_reveal
        self.drawer_end = self.drawer_reveal
        self.panel_animation.setStartValue(0.0)
        self.panel_animation.setEndValue(1.0)
        self.panel_animation.start()

    def finish_tray_animation(self):
        if not self.hiding_to_tray:
            return
        if self.taskbar_timer.enabled:
            self._native_minimizing = True
            try:
                self.showMinimized()
            finally:
                self._native_minimizing = False
        else:
            self.hide()
        self.hiding_to_tray = False
        self.settings_open = False
        self.expanded = False
        self.details.hide()
        self.expand_button.setText('Показати графік ↓')
        self.drawer_reveal = 0.0
        self.arrange_panels()

    def closeEvent(self, event):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.hide_to_tray()
            event.ignore()
        else:
            self.quit_app()
            event.ignore()

    def quit_app(self):
        self.taskbar_timer.enabled = False
        self.pending_drawer_page = None
        self.quitting = True
        if hasattr(self, 'updates') and self.updates.worker is not None:
            self.updates.worker.requestInterruption()
        self.event_toast.stop()
        self.overlay.hide()
        self.poll_timer.stop()
        self.hide()
        self.tray.hide()
        if self.schedule_worker is None and (not hasattr(self, 'updates') or self.updates.worker is None):
            QApplication.instance().quit()

