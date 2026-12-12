"""Build the about page controls and signal connections."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel
from blackout_tracker.core.version import VERSION
from blackout_tracker.ui.settings_pages.page_layout import section

def build_about_page(self):
    layout = section(self, f'BlackoutTracker · {VERSION}', 5)
    about = QLabel(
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
        'Автор BT — <a href="https://github.com/akoval29">akoval29</a>. <a href="https://github.com/akoval29/BlackoutTracker">Код і нові версії на GitHub</a>. Про помилку напишіть у вкладці «Повідомити про баг», а ідею запропонуйте в <a href="https://github.com/akoval29/BlackoutTracker/issues">Issues</a>. Налаштування, збережені графіки й журнал залишаються на вашому комп’ютері.</p>')
    about.setWordWrap(True)
    about.setTextFormat(Qt.TextFormat.RichText)
    about.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    about.setOpenExternalLinks(True)
    about.setStyleSheet('font-size: 13px; color: #d5dfed;')
    # Keep links readable on the dark panel without changing other labels.
    about.setText(about.text().replace('<a href=', '<a style="color: #86e9cf;" href='))
    self.about_scroll = self.section_scrolls[5]
    layout.addWidget(about)
