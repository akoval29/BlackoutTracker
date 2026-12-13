"""Build the about page controls and signal connections."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTabBar, QVBoxLayout
from blackout_tracker.core.resources import load_app_icon
from blackout_tracker.core.version import VERSION
from blackout_tracker.services.release_updates import DOWNLOAD_URL
from blackout_tracker.ui.components.donation_panel import DonationPanel, CopyLinkButton
from blackout_tracker.ui.settings_pages.page_layout import CONTROL_HEADING_STYLE, section


def description(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet('font-size: 13px; color: #d5dfed;')
    return label


def heading(text):
    label = description(text)
    label.setStyleSheet(CONTROL_HEADING_STYLE)
    return label


def download_card(button):
    card = QFrame()
    card.setObjectName('downloadCard')
    card.setStyleSheet('#downloadCard { background: #223247; border-radius: 8px; }')
    body = QVBoxLayout(card)
    body.setContentsMargins(14, 14, 14, 14)
    body.setSpacing(12)
    row = QHBoxLayout()
    row.setSpacing(12)
    icon = QLabel()
    icon.setPixmap(load_app_icon().pixmap(48, 48))
    row.addWidget(icon)
    row.addWidget(description('<b>BlackoutTracker для Windows</b><br>'
                              'Остання версія · ZIP-архів · GitHub'), 1)
    body.addLayout(row)
    body.addWidget(button)
    return card


def build_about_page(self):
    from blackout_tracker.ui.panels.bug_report_panel import BugReportPanel

    layout = section(self, f'BlackoutTracker · {VERSION}', 5)
    self.about_tabs = QTabBar()
    self.about_tabs.setAccessibleName('Про програму, підтримка та поширення')
    self.about_tabs.setCursor(Qt.CursorShape.PointingHandCursor)
    self.about_tabs.setDrawBase(False)
    self.about_tabs.setExpanding(False)
    self.about_tabs.setUsesScrollButtons(True)
    self.about_tabs.setElideMode(Qt.TextElideMode.ElideNone)
    self.about_tabs.setStyleSheet(self.tabs.styleSheet())
    for name in ('Про нас', 'На каву розробнику', 'Поділитися посиланням', 'Знайшли баг?'):
        self.about_tabs.addTab(name)
    header = self.section_headers[5]
    header.addStretch()
    header.addWidget(self.about_tabs)
    about = description(
        '<p><b>BlackoutTracker (BT)</b><br>'
        'Безкоштовна програма для Windows із відкритим кодом. Допомагає спланувати справи за графіком відключень і стежити за повітряними тривогами. Щоб почати, розпакуйте архів і запустіть програму.</p>'
        '<p><b>З чого почати</b><br>'
        'У вкладці «Моя локація» виберіть територію для сповіщень про тривоги. Для графіка перевірте регіон, виберіть оператора, якщо їх кілька, і вкажіть чергу для своєї адреси. Час у програмі вказано за Києвом.</p>'
        '<p><b>Графік і таймер</b><br>'
        'Натисніть квадрат між «−» і «×» або сам таймер, щоб побачити графік на сьогодні й завтра. Повторний клік згорне графік. Таймер показує час до наступного відключення або відновлення світла за планом. BT не вимірює, чи є світло вдома.</p>'
        '<p><b>Що означають знаки</b><br>'
        '<b>≈</b> означає, що діють екстрені відключення й відлік орієнтовний. Світло може зникнути навіть у зелений проміжок.<br><b>∞</b> означає, що за доступним графіком час наступної події невідомий.</p>'
        '<p><b>Повітряні тривоги</b><br>'
        'Біля таймера видно стан тривоги й час оновлення. Деталі є у вкладці «Моя локація». Дані Alerts.in.ua можуть надходити із затримкою. Якщо оновлення припинилися, це не означає відбій.</p>'
        '<p><b>Віджет і сповіщення</b><br>'
        'Виведіть таймер на робочий стіл або панель завдань. У вкладках «Сповіщення» та «Звук» окремо виберіть, про які події хочете прочитати на екрані, а про які почути українською, англійською чи німецькою.</p>'
        '<p><b>Де перевірити зміни</b><br>'
        'Відкрийте «Журнал подій», щоб порівняти графіки або переглянути тривоги й відбої. Якщо дані не оновлюються, натисніть «Інтернет» для перевірки з’єднання. У вкладці «Оновлення» можна оновити дані вручну, перевірити версію BT й увімкнути запуск разом із Windows.</p>'
        '<p><b>Проєкт і зв’язок</b><br>'
        'Автор BT — <a href="https://github.com/akoval29">akoval29</a>. <a href="https://github.com/akoval29/BlackoutTracker">Код і нові версії на GitHub</a>. Про помилку напишіть у вкладці «Знайшли баг?», а ідею запропонуйте в <a href="https://github.com/akoval29/BlackoutTracker/issues">Issues</a>. Налаштування, збережені графіки й журнал залишаються на вашому комп’ютері.</p>')
    about.setTextFormat(Qt.TextFormat.RichText)
    about.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    about.setOpenExternalLinks(True)
    # Keep links readable on the dark panel without changing other labels.
    about.setText('<style>p { margin: 8px 0; }</style>' +
                  about.text().replace('<a href=', '<a style="color: #86e9cf;" href='))
    self.about_scroll = self.section_scrolls[5]
    support_title = heading('Підтримайте розробку BlackoutTracker')
    support = description(
        'Відскануйте QR-код або відкрийте Банку в браузері. Суму внеску обираєте ви.')
    self.donations = DonationPanel()
    share_title = heading('Поділіться BlackoutTracker з рідними та знайомими')
    share = description(
        'Скопіюйте пряме посилання на завантаження та вставте його в повідомлення '
        'у месенджері або допис у соцмережі за допомогою <b>Ctrl+V</b>.')
    self.share_download = CopyLinkButton('Скопіювати посилання на завантаження', DOWNLOAD_URL)
    download = download_card(self.share_download)
    share_note = description('Кнопка лише копіює посилання в буфер обміну. Ви самі обираєте, кому його надіслати.')
    share_note.setStyleSheet('font-size: 12px; color: #b8c8da;')
    self.bug_report = BugReportPanel()
    self.bug_report.collector = self.report_collector
    pages = ((about,), (support_title, support, self.donations),
             (share_title, share, download, share_note), (self.bug_report,))
    for page in pages:
        for widget in page:
            layout.addWidget(widget, 1 if widget is self.bug_report else 0)
    # Only the report editor should grow with the window.
    layout.setAlignment(Qt.AlignmentFlag(0))
    layout.addStretch()

    def switch_page(index):
        layout.setStretch(layout.count() - 1, 0 if index == 3 else 1)
        for number, page in enumerate(pages):
            for widget in page:
                widget.setVisible(number == index)
        self.about_scroll.verticalScrollBar().setValue(0)

    self.about_tabs.currentChanged.connect(switch_page)
    switch_page(0)
