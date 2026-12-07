"""Build the about page controls and signal connections."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel
from blackout_tracker.version import VERSION
from blackout_tracker.ui.settings_pages.page_layout import section

def build_about_page(self):
    layout = section(self, f'BlackoutTracker · {VERSION}', 5)
    about = QLabel(
        '<p><b>Безкоштовний помічник для планування дня зі світлом.</b><br>'
        'Portable-застосунок для Windows із відкритим кодом. Користування безкоштовне; '
        'встановлювати Python чи інші компоненти не потрібно.</p>'
        '<p><b>Проєкт та автор</b><br>'
        'BlackoutTracker розвиває <a href="https://github.com/akoval29">akoval29</a>. '
        'Код і нові версії доступні в '
        '<a href="https://github.com/akoval29/BlackoutTracker">репозиторії на GitHub</a>. '
        'Є ідея або знайшли помилку? '
        '<a href="https://github.com/akoval29/BlackoutTracker/issues">Напишіть у розділі Issues</a>.</p>'
        '<p><b>Як це працює</b><br>'
        'Оберіть регіон і чергу: програма періодично перевіряє графік, показує відлік '
        'до наступної події та зберігає зміни в журналі. Є віджет і звукові попередження. '
        'Після закриття вікна програма продовжує працювати в треї. '
        'Усі години — за Києвом; налаштування, кеш і журнал зберігаються локально.</p>'
        '<p><b>Що варто знати</b><br>'
        'Графік — це план, а не вимірювання наявності електрики. Під час екстрених відключень '
        'він може не діяти. Без інтернету показується збережений графік; застарілі дані позначаються. '
        'Знак ∞ означає, що час наступної події невідомий, а не гарантію безперервного світла.</p>')
    about.setWordWrap(True)
    about.setTextFormat(Qt.TextFormat.RichText)
    about.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    about.setOpenExternalLinks(True)
    about.setStyleSheet('font-size: 13px; color: #d5dfed;')
    # Keep links readable on the dark panel without changing other labels.
    about.setText(about.text().replace('<a href=', '<a style="color: #86e9cf;" href='))
    self.about_scroll = self.section_scrolls[5]
    layout.addWidget(about)
