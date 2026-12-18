"""Main window, service wiring and presentation of the current countdown."""
from blackout_tracker.ui.theme import MAIN_CARD_DIVIDER_STYLE
from blackout_tracker.ui.components.styled_button import WindowControlButton, StyledButton as QPushButton
from blackout_tracker.ui.components.expand_button import ExpandButton
from blackout_tracker.ui.components.panel_animation import create_panel_animation
from blackout_tracker.services.event_journal import EventJournal
from blackout_tracker.ui.panels.event_journal_panel import EventJournalPanel
from blackout_tracker.services.toast_queue import EventToast
from blackout_tracker.services.text_notifications import ThreatChanges
from blackout_tracker.services.network_monitor import NetworkMonitor
import os
from functools import cached_property
from blackout_tracker.alerts.state import AirAlertsState
from blackout_tracker.alerts.audio import AirAlertAudio
from blackout_tracker.audio.events import AirDataSounds, startup_messages
from blackout_tracker.alerts.client import AirAlertsClient, DEFAULT_ENDPOINT
from blackout_tracker.ui.widgets.compact_air_alert import CompactAirAlert
import sys
import time
from blackout_tracker.power.schedule import emergency_widget_state, countdown_state, widget_schedule_hint
from datetime import datetime
from PySide6.QtCore import Qt, QTimer, QRect, QPoint, QEvent
from PySide6.QtWidgets import QStackedWidget, QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSystemTrayIcon, QMenu, QFrame, QScrollArea, QSizePolicy, QLayout, QAbstractButton, QAbstractSlider, QAbstractSpinBox
from blackout_tracker.core.settings import load_settings, SOUND_MESSAGES, AIR_VARIANTS
from blackout_tracker.power.notifications import AlertState, ScheduleSounds
from blackout_tracker.ui.widgets.schedule_chart import ScheduleChart
from blackout_tracker.ui.components.side_selector import SideSelector
from blackout_tracker.platform_windows.outside_click_monitor import OutsideClickMonitor
from blackout_tracker.power.regions import REGIONS
from blackout_tracker.power.schedule import KYIV_TIMEZONE, is_schedule_fresh, widget_color
from blackout_tracker.core.resources import load_app_icon
from blackout_tracker.ui.panels.settings_panel import SettingsPanel
from blackout_tracker.audio.player import play_message, get_player
from blackout_tracker.ui.widgets.countdown_widget import CountdownWidget
from blackout_tracker.platform_windows.taskbar_timer import TaskbarTimer
from blackout_tracker.core.refresh_policy import SCHEDULE_REFRESH_MINUTES
from blackout_tracker.ui.components.activity import Spinner
from blackout_tracker.ui.window_layout import WindowLayoutMixin
from blackout_tracker.controllers.network_status import NetworkStatusMixin
from blackout_tracker.controllers.connectivity import ConnectivityCoordinator
from blackout_tracker.controllers.schedule_controller import ScheduleController
from blackout_tracker.controllers.alerts_controller import AlertsController
from blackout_tracker.controllers.overlay_controller import OverlayController
from blackout_tracker.controllers.settings_controller import SettingsController


class MainWindow(WindowLayoutMixin, NetworkStatusMixin, ScheduleController, AlertsController, OverlayController, SettingsController, QMainWindow):
    def __init__(self, folder, group, *, realtime=False):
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
        self.text_outage_alerts = AlertState()
        self.threat_changes = ThreatChanges()
        self.announced_versions = set()
        self.schedule_checked = False
        self.overlay = CountdownWidget()
        self.taskbar_timer = TaskbarTimer(self)
        self.audio_active = False
        self.overlay.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.preferences['overlay_topmost'])
        self.overlay.set_opacity_percent(self.preferences['overlay_opacity'])
        self.overlay.dismissed.connect(self.dismiss_overlay)
        self.overlay.activated.connect(self.toggle_from_overlay)
        self.overlay.dragged.connect(self.save_overlay_coordinates)
        self.widget_manually_enabled = self.preferences['overlay_enabled']
        self.schedule = None
        self.schedule_worker = None
        self.schedule_result = None
        self.schedule_next_request_at = 0
        self.offline = False
        self.quitting = False
        self.live_updates = None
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
        self._panel_press = None
        root.setCursor(Qt.CursorShape.PointingHandCursor)
        root.setObjectName('mainPanel')
        root.setStyleSheet('#mainPanel { background: #202b3b; border-top-left-radius: 14px; }')
        self.main_corner_rounded = True
        self.drawer_clip = QWidget(self.container)
        self.drawer_clip.setObjectName('drawerClip')
        self.drawer_clip.setStyleSheet('#drawerClip { background: transparent; }')
        self.settings_panel = SettingsPanel(self.preferences)
        from blackout_tracker.services.bug_report import collect_diagnostics
        self.settings_panel.report_collector = lambda: collect_diagnostics(self)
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
        self.network_monitor = NetworkMonitor(self)
        self.destroyed.connect(self.network_monitor.stop)
        self.network_monitor.interval_seconds = self.preferences.get('network_check_seconds', 60)
        self.network_monitor.set_enabled(self.preferences.get('network_monitor_enabled', True))
        self.settings_panel.saved.connect(self.apply_settings)
        self.settings_panel.opacity_preview_requested.connect(self.overlay.set_opacity_percent)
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
        self.activity = QLabel()
        self.activity.setFixedSize(16, 16)
        header.addWidget(self.activity)
        self.activity_spinner = Spinner(self.activity)
        header.addStretch(1)
        self.widget_button = QPushButton('Віджет: викл')
        self.widget_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.widget_button.setStyleSheet('font-size: 12px; padding: 9px 7px; outline: none;')
        # Reserve the wider "викл" label so toggling does not shift the header.
        self.widget_button.setMinimumWidth(self.widget_button.sizeHint().width())
        self.widget_button.clicked.connect(self.toggle_overlay)
        header.addWidget(self.widget_button)
        header.addStretch(1)
        self.minimize_button = WindowControlButton()
        self.minimize_button.clicked.connect(self.hide_to_tray)
        header.addWidget(self.minimize_button)
        self.expand_button = ExpandButton()
        self.expand_button.clicked.connect(self.toggle_expanded)
        header.addWidget(self.expand_button)
        self.exit_button = WindowControlButton(exits_app=True)
        self.exit_button.clicked.connect(self.quit_app)
        header.addWidget(self.exit_button)
        layout.addLayout(header)
        # Start without highlighting the first header button. Tab still reaches all four.
        self.main_panel.setFocus()
        self.subtitle = QLabel()
        self.subtitle.setObjectName('muted')
        self.status_card = card = QFrame()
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
        self.update_status_label = self.chart.update_status_label
        row = QHBoxLayout()
        self.refresh_button = self.settings_panel.refresh_button
        self.refresh_button.clicked.connect(self.refresh)
        self.settings = QPushButton('Налаштування')
        self.settings.clicked.connect(self.configure)
        row.addWidget(self.settings)
        self.journal_button = QPushButton('Журнал подій')
        self.journal_button.clicked.connect(self.show_journal)
        row.addWidget(self.journal_button)
        self.network_button = QPushButton('Інтернет')
        self.network_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.network_button.setAccessibleName('Стан інтернету. Відкрити діагностику')
        self.network_button.clicked.connect(self.show_network)
        row.addWidget(self.network_button)
        details_layout.addLayout(row)

        layout.addWidget(self.details, 1)
        self.details.hide()
        self.network_monitor.changed.connect(self.update_network_indicator)
        self.update_network_indicator()
        self.tray = QSystemTrayIcon(load_app_icon(), self)
        menu = QMenu(self)
        menu.addAction('Відкрити графік', self.reveal)
        menu.addAction('Оновити', self.refresh)
        menu.addAction('Налаштування', self.configure)
        menu.addAction('Журнал подій', self.show_journal)
        menu.addAction('На каву розробнику', self.open_donations)
        menu.addSeparator()
        menu.addAction('Вийти', self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.activated)
        self.load_cache()
        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self._periodic_tick)
        self.tick_timer.start(1000)
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.refresh_automatically)
        self.poll_timer.setInterval(SCHEDULE_REFRESH_MINUTES * 60_000)
        if self.preferences.get('auto_schedule_updates', True):
            self.poll_timer.start()
        self.audio_player = get_player()
        self.audio_player.set_volume_percent(self.preferences['audio_volume'])
        self.settings_panel.volume_preview_requested.connect(self.audio_player.set_volume_percent)
        self.audio_player.intro_id = self.preferences.get('audio_intro', 'pop')
        self.audio_player.activity_changed.connect(self.audio_activity_changed)
        self.audio_player.notification_changed.connect(self.tick)
        self.audio_active = self.audio_player.is_active
        self.overlay.set_audio_active(self.audio_active)
        self.air_state = AirAlertsState()
        self.network_monitor.connectivity_lost.connect(self.mark_alert_connection_lost)
        self.air_audio = AirAlertAudio(self.audio_player)
        self.air_data_sounds = AirDataSounds()
        self.air_payload = None
        self.air_client = AirAlertsClient(os.environ.get('BT_AIR_ALERTS_URL', DEFAULT_ENDPOINT), self)
        self.connectivity = ConnectivityCoordinator(self)
        self.air_client.started.connect(self.settings_panel.alert_update_button.begin)
        for button in (self.refresh_button, self.settings_panel.alert_update_button):
            button.spinner.changed.connect(self.update_activity)
        self.air_client.received.connect(self.receive_air_alerts)
        self.air_client.select(self.preferences.get('alert_location_uid'))
        self.air_timer = QTimer(self)
        self.air_timer.timeout.connect(self.update_air_alerts)
        self.air_timer.start(1000)
        QApplication.instance().aboutToQuit.connect(self.air_client.stop)
        self.update_air_alerts()
        self.settings_panel.alert_update_button.clicked.connect(self.air_client.refresh_manually)
        self.settings_panel.alert_update_button.clicked.connect(self.update_refresh_controls)
        if realtime:
            from blackout_tracker.services.realtime import LiveUpdates
            self.live_updates = LiveUpdates(self)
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
        QApplication.instance().aboutToQuit.connect(self.network_monitor.stop)
        self.network_monitor.start()
        if not self.live_updates or 'p' not in self.live_updates.enabled:
            QTimer.singleShot(0, self, self.refresh_automatically)


    def show_app_update(self, version=None, *, busy=False, message=None):
        if version and not busy and version not in self.announced_versions:
            self.announced_versions.add(version)
            self.event_toast.enqueue([{'toast_kind': 'app_update',
                'title': f'Доступна нова версія BT {version}',
                'description': 'Перегляньте опис змін і оновіть програму зі збереженням налаштувань.',
                'action_text': 'Перейти до оновлення', 'action': self.open_update_settings}])
        self.app_update_card.setVisible(bool(version))
        self.app_update_title.setText(f'Доступна нова версія {version}' if version else '')
        self.app_update_button.setEnabled(not busy)
        self.app_update_button.setText(message if busy and message else 'Оновити й перезапустити')
        self.app_update_note.setText(message if message and not busy else 'Ваші налаштування збережуться')
        self.update_content_height()

    def open_update_settings(self):
        self.open_settings_tab(4)

    def open_donations(self):
        self.open_settings_tab(5)
        self.settings_panel.about_tabs.setCurrentIndex(1)
        self.settings_panel.about_scroll.verticalScrollBar().setValue(0)

    def open_settings_tab(self, index):
        self.reveal()
        if not self.expanded:
            self.toggle_expanded()
        self.pending_drawer_page = None
        self.settings_panel.tabs.setCurrentIndex(index)
        self.open_drawer_page(self.settings_scroll)


    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_panels()


    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, 'outside_clicks') and not self.taskbar_timer.changing:
            self.tick()
        if self.taskbar_timer.changing:
            if hasattr(self, 'outside_clicks') and not self.isMinimized() and not self.taskbar_timer.enabled:
                self.outside_clicks.start()
            return
        if not self.expanded:
            self.panel_height = 0.0
            self.anchor(animate=True)
        else:
            self.anchor()
        if hasattr(self, 'outside_clicks') and not self.taskbar_timer.enabled and not self.isMinimized():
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
            QTimer.singleShot(0, self, self.reveal_compact)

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
        if (event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)
                and event.button() == Qt.MouseButton.LeftButton and self.isVisible()
                and isinstance(watched, QWidget)
                and (watched == self.main_panel or self.main_panel.isAncestorOf(watched))):
            start, self._panel_press = self._panel_press, None
            control = watched
            while control != self.main_panel:
                if isinstance(control, (QAbstractButton, QComboBox, QAbstractSlider, QAbstractSpinBox)):
                    return False
                control = control.parentWidget()
            point = event.globalPosition().toPoint()
            if event.type() == QEvent.Type.MouseButtonPress:
                self._panel_press = point
            elif start is not None and (point - start).manhattanLength() < QApplication.startDragDistance():
                self.toggle_expanded()
            return True
        return super().eventFilter(watched, event)

    def update_refresh_controls(self):
        self.refresh_button.deadline = self.schedule_next_request_at
        alerts = self.settings_panel.alert_update_button
        alerts.deadline = max(self.air_client.retry_at, self.air_client.next_manual_request_at)
        self.refresh_button.render_state()
        alerts.render_state()

    def update_activity(self):
        schedule = self.refresh_button.spinner.active
        alerts = self.settings_panel.alert_update_button.spinner.active
        names = [name for name, active in (('графік', schedule), ('тривоги', alerts)) if active]
        self.activity.setToolTip('Оновлюємо ' + ' і '.join(names) if names else '')
        self.activity_spinner.set_busy(bool(names), delayed=False)
        if self.chart.skeleton != (schedule and self.schedule is None):
            self.update_chart()
            QTimer.singleShot(0, self, self.update_content_height)

    def unavailable_services(self):
        """Confirmed failures only; an unselected/paused service is not broken."""
        failures = set()
        if (self.preferences.get('auto_schedule_updates', True) and self.region and self.group
                and self.schedule_checked and (self.offline or not is_schedule_fresh(self.schedule, datetime.now(KYIV_TIMEZONE)))):
            failures.add('schedule')
        if (self.preferences.get('auto_alert_updates', True)
                and self.preferences.get('alert_location_uid') and self.air_client.endpoint
                and self.air_client.attempt_completed
                and getattr(self, 'air_service_status', None) in ('unavailable', 'stale')):
            failures.add('alerts')
        return failures

    def play_notification(self, message_id):
        key = next((key for key, value in SOUND_MESSAGES.items() if value == message_id), None)
        if key and self.preferences.get(key, False) and self.preferences['audio_language'] != 'none':
            play_message(message_id, self.preferences['audio_language'], enabled_fragments=self.preferences.get('audio_fragments'))

    def startup_audio(self):
        from blackout_tracker.core.version import VERSION
        try:
            messages = startup_messages(self.folder, VERSION)
        except OSError:
            return
        for message in messages:
            self.play_notification(message)

    def update_chart(self, now=None):
        now = now or datetime.now(KYIV_TIMEZONE)
        self.chart.set_schedule(self.schedule, now,
                                saved_copy=self.offline or not is_schedule_fresh(self.schedule, now),
                                loading=self.refresh_button.spinner.active,
                                waiting=not self.schedule_checked and self.preferences.get('auto_schedule_updates', True))

    def _periodic_tick(self):
        self.tick(background=not self.isVisible() or self.isMinimized())

    def tick(self, *_signal_args, background=False):
        if not background:
            self.update_refresh_controls()
            if self.settings_open and self.drawer_pages.currentWidget() is self.__dict__.get("network_panel"):
                self.update_network_services()
        now = datetime.now(KYIV_TIMEZONE)
        power = countdown_state(self.schedule, now, self.offline)
        label, target, color, countdown, emergency, stale = power
        emergency_key = (self.region, self.group, now.date()) if emergency else None
        if emergency_key != getattr(self, '_emergency_key', None):
            self._emergency_key = emergency_key
            self._emergency_started = time.monotonic()
        notice = '\nДіють екстрені відключення' if emergency else ''
        tooltip = f"{REGIONS.get(self.region, 'Графіки недоступні')} · Черга {self.group}\n{label}\n{countdown}{notice}"
        if self.tray.toolTip() != tooltip:
            self.tray.setToolTip(tooltip)
        if not background:
            self.update_service_hint()
            if stale and not (self.offline and self.schedule_checked):
                self.warning.setText('Дані застаріли. Розклад і відлік можуть бути неактуальними.')
            self.warning.setVisible(bool(self.warning.text()))
            self.subtitle.setText(f"{REGIONS.get(self.region, 'Графіки недоступні')}  /  Черга {self.group}")
            self.status.setText(label)
            self.countdown.setText(countdown)
            self.target.setText('Діють екстрені відключення' if emergency else
                                f'{target:%d.%m о %H:%M} · за графіком' if target else 'Очікуємо наступну відому подію')
            if color != getattr(self, '_countdown_color', None):
                self._countdown_color = color
                self.countdown.setStyleSheet(f'font-size: 40px; font-weight: 650; color: {color};')
            self.update_chart(now)
            layout_key = (label, self.warning.text(), self.subtitle.text(), self.target.text(),
                          len(countdown), self.expanded, now.date(), id(self.schedule))
            if layout_key != getattr(self, '_layout_key', None):
                self._layout_key = layout_key
                QTimer.singleShot(0, self, self.update_content_height)
        if not self.quitting:
            visible = self.evaluate_schedule_notifications(now)
            display = self.preferences.get('overlay_display', 'widget')
            enabled = (visible and self.widget_manually_enabled) or self.audio_active
            widget_text = 'Екстрені' if emergency else countdown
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
                style = self.preferences.get('overlay_style', 'gradient')
                if self.preferences.get('overlay_air_indicator', False):
                    style = AIR_VARIANTS[style]
                self.overlay.present(widget_label, widget_text, widget_tint, self.preferences['overlay_position'],
                                     self.preferences.get('overlay_coordinates'), self.preferences.get('overlay_scale', 100), style,
                                     schedule_hint=widget_schedule_hint(power, now))
            else:
                self.overlay.hide()
            self.sync_widget_button()

    def configure(self):
        self.toggle_drawer_page(self.settings_scroll)

    def show_journal(self):
        self.toggle_drawer_page(self.journal_panel)

    @cached_property
    def network_panel(self):
        from blackout_tracker.ui.panels.network_panel import NetworkPanel
        panel = NetworkPanel(self.network_monitor)
        panel.enabled_changed.connect(self.set_network_enabled)
        panel.schedule_changed.connect(self.set_network_schedule)
        self.drawer_pages.addWidget(panel)
        return panel

    def show_network(self):
        self.toggle_drawer_page(self.network_panel)


    def clear_journal(self):
        self.event_journal.clear()
        self.journal_panel.refresh(self.event_journal)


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
        self.expand_button.set_expanded(False)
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
        self.expand_button.set_expanded(False)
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
        self.settings_panel.flush_slider_save()
        self.tray.hide()
        self.quitting = True
        if self.live_updates:
            self.live_updates.stop()
        self.tick_timer.stop()
        self.air_timer.stop()
        self.air_client.stop()
        self.network_monitor.stop()
        self.taskbar_timer.enabled = False
        self.pending_drawer_page = None
        if hasattr(self, 'updates') and self.updates.worker is not None:
            self.updates.worker.requestInterruption()
        self.event_toast.stop()
        self.overlay.hide()
        self.poll_timer.stop()
        self.hide()
        if self.schedule_worker is None and (not hasattr(self, 'updates') or self.updates.worker is None):
            QApplication.instance().quit()
