import uuid
from blackout_tracker.ui.components.activity import Spinner
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QSizePolicy
from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
from blackout_tracker.services.bug_report import make_report
from blackout_tracker.services.bug_report_client import BugReportClient, validate_report
from blackout_tracker.ui.components.collapsible_panel import CollapsiblePanel


class BugReportPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(1)
        self.collector = None
        self.diagnostics = None
        self.report_id = str(uuid.uuid4())
        self.client = BugReportClient(self)
        self.client.completed.connect(self.sent)
        self.pending_report = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        note = QLabel(
            '<b>Як повідомити про помилку</b><br>'
            'Опишіть, що ви зробили, чого очікували й що сталося. Залиште електронну адресу, '
            'якщо хочете, щоб розробник міг уточнити деталі. Не додавайте паролі чи інші секрети.<br><br>'
            '<b>Що входить до звіту</b><br>'
            'Достатньо опису. «Зібрати діагностику» додає версії BT і Windows, параметри екранів, '
            'стан вікон і частину налаштувань BT. Діагностика не містить імені користувача, '
            'шляхів до файлів чи знімків екрана. Її можна прибрати до надсилання.<br><br>'
            'Лише після натискання «Відправити звіт» BT надсилає розробнику через Firebase '
            'опис, вказану адресу та додану діагностику.')
        note.setWordWrap(True)
        note.setStyleSheet('color: #c0ccdc; font-size: 12px; padding: 4px;')
        self.help_button = QPushButton('Довідка')
        self.help_button.setCheckable(True)
        self.help_button.setAccessibleName('Показати або приховати довідку про звіт')
        self.help_button.setStyleSheet('QPushButton { padding: 4px 12px; font-size: 12px; }')
        self.help_panel = CollapsiblePanel()
        self.help_panel.body.addWidget(note)
        heading = QHBoxLayout()
        heading.addWidget(QLabel('Електронна пошта (необов’язково)'), 1)
        heading.addWidget(self.help_button)
        layout.addLayout(heading)
        layout.addWidget(self.help_panel)
        self.help_panel.set_expanded(False, animate=False)
        self.help_button.toggled.connect(self.help_panel.set_expanded)
        self.email = QLineEdit()
        self.email.setMaxLength(254)
        self.email.setPlaceholderText('Щоб ми могли уточнити деталі')
        self.email.setAccessibleName('Електронна пошта (необов’язково)')
        layout.addWidget(self.email)
        layout.addWidget(QLabel('Опис проблеми'))
        self.description = QPlainTextEdit()
        self.description.setPlaceholderText('Що сталося? Що ви очікували? Як повторити проблему?')
        self.description.setAccessibleName('Опис проблеми')
        self.description.setMinimumHeight(60)
        self.description.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        layout.addWidget(self.description, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(20)
        self.actions.setDirection(QBoxLayout.Direction.TopToBottom)
        self.collect_button = QPushButton('Зібрати діагностику')
        self.collect_button.setFlat(True)
        self.collect_button.setStyleSheet(
            'QPushButton { background: transparent; border: 1px solid #617792; color: #c0ccdc; }'
            'QPushButton:hover { background: #34485e; border-color: #90aac5; color: #f2f6fc; }'
            'QPushButton:pressed { background: #26374a; }')
        self.collect_button.clicked.connect(self.toggle_diagnostics)
        self.collect_hint = QLabel('Додає технічні дані. Необов’язково, але бажано.')
        self.send_button = QPushButton('Відправити звіт')
        self.send_spinner = Spinner(self.send_button)
        self.send_button.setStyleSheet(
            'QPushButton:enabled { background: #285e53; color: #c6fff0; border: 1px solid #72cfb5; font-weight: 600; }'
            'QPushButton:enabled:hover { background: #347565; border-color: #a2f5de; }'
            'QPushButton:enabled:pressed { background: #204b42; }')
        self.send_button.clicked.connect(self.send)
        send_hint = QLabel('Надсилає опис і додану діагностику розробнику.')
        for button, hint in ((self.collect_button, self.collect_hint), (self.send_button, send_hint)):
            group = QHBoxLayout()
            group.setSpacing(8)
            hint.setWordWrap(True)
            hint.setStyleSheet('color: #b8c8da; font-size: 11px;')
            group.addWidget(button)
            group.addWidget(hint, 1)
            self.actions.addLayout(group, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.hide()
        layout.addWidget(self.status)
        layout.addLayout(self.actions)
        self.setStyleSheet('QLineEdit, QPlainTextEdit { background: #202b3b; color: #f2f6fc; border: 1px solid #526985; border-radius: 6px; padding: 7px; outline: none; }')

    def resizeEvent(self, event):
        narrow = event.size().width() < 540
        self.actions.setDirection(QBoxLayout.Direction.TopToBottom if narrow
                                  else QBoxLayout.Direction.LeftToRight)
        self.actions.setSpacing(8 if narrow else 20)
        super().resizeEvent(event)

    def report(self):
        return make_report(self.email.text(), self.description.toPlainText(), self.diagnostics, self.report_id)

    def set_status(self, text):
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def collect(self):
        try:
            if self.collector is None:
                raise RuntimeError('Diagnostics provider unavailable')
            self.diagnostics = self.collector()
        except Exception:
            self.set_status('Не вдалося зібрати діагностику. Спробуйте ще раз.')
            return
        self.collect_button.setText('Прибрати діагностику')
        self.collect_hint.setText('Технічні дані додано. Натисніть, щоб прибрати.')
        self.set_status('Діагностику додано до звіту. Дані описують стан на момент збору.')

    def toggle_diagnostics(self):
        if self.diagnostics is None:
            self.collect()
        else:
            self.remove_diagnostics()

    def remove_diagnostics(self):
        self.diagnostics = None
        self.collect_button.setText('Зібрати діагностику')
        self.collect_hint.setText('Додає технічні дані. Необов’язково, але бажано.')
        self.set_status('Діагностику прибрано. Можна надіслати лише опис проблеми.')

    def set_sending(self, sending):
        for widget in (self.email, self.description, self.collect_button, self.send_button):
            widget.setEnabled(not sending)
        self.send_spinner.set_busy(sending)
        self.send_button.setText('Надсилання…' if sending else 'Відправити звіт')

    def send(self):
        if self.client.reply is not None:
            return
        report = self.report()
        error = validate_report(report)
        if error:
            self.set_status(error)
            return
        # Preserve the exact payload on retry after an ambiguous network failure.
        if self.pending_report:
            fields = ('email', 'description', 'diagnostics')
            if all(report[key] == self.pending_report[key] for key in fields):
                report = self.pending_report
            else:
                self.report_id = str(uuid.uuid4())
                report = self.report()
        self.pending_report = report
        self.set_sending(True)
        self.set_status('Надсилаємо звіт…')
        self.client.send(report)

    def sent(self, success, message):
        self.set_sending(False)
        if not success:
            self.set_status(message)
            return
        self.pending_report = None
        self.report_id = str(uuid.uuid4())
        self.description.clear()
        self.email.clear()
        self.remove_diagnostics()
        self.set_status(f'Дякуємо! Звіт отримано. Номер: {message}')
