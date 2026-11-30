import uuid
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit
from blackout_tracker.ui.styled_button import StyledButton as QPushButton
from blackout_tracker.bug_report import make_report
from blackout_tracker.bug_report_client import BugReportClient, validate_report


class BugReportPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.collector = None
        self.diagnostics = None
        self.report_id = str(uuid.uuid4())
        self.client = BugReportClient(self)
        self.client.completed.connect(self.sent)
        self.pending_report = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        note = QLabel('Опишіть проблему та надішліть звіт розробнику. Пошта й діагностика необов’язкові. Діагностика допоможе знайти причину: вона містить версію програми, системи та технічні налаштування, без імені користувача, шляхів або знімків екрана. Натискаючи «Відправити звіт», ви передаєте вміст звіту до Firebase. Не додавайте паролі чи інші секрети.')
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(QLabel('Електронна пошта (необов’язково)'))
        self.email = QLineEdit()
        self.email.setMaxLength(254)
        self.email.setPlaceholderText('Щоб ми могли уточнити деталі')
        self.email.setAccessibleName('Електронна пошта (необов’язково)')
        layout.addWidget(self.email)
        layout.addWidget(QLabel('Опис проблеми'))
        self.description = QPlainTextEdit()
        self.description.setPlaceholderText('Що сталося? Що ви очікували? Як повторити проблему?')
        self.description.setAccessibleName('Опис проблеми')
        self.description.setMinimumHeight(100)
        layout.addWidget(self.description)
        actions = QHBoxLayout()
        actions.setSpacing(20)
        self.collect_button = QPushButton('Зібрати діагностику')
        self.collect_button.clicked.connect(self.toggle_diagnostics)
        self.collect_hint = QLabel('Додає технічні дані. Необов’язково, але бажано.')
        self.send_button = QPushButton('Відправити звіт')
        self.send_button.clicked.connect(self.send)
        send_hint = QLabel('Надсилає опис і додану діагностику розробнику.')
        for button, hint in ((self.collect_button, self.collect_hint), (self.send_button, send_hint)):
            group = QHBoxLayout()
            group.setSpacing(8)
            hint.setWordWrap(True)
            hint.setStyleSheet('color: #b8c8da; font-size: 11px;')
            group.addWidget(button)
            group.addWidget(hint, 1)
            actions.addLayout(group, 1)
        layout.addLayout(actions)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.setStyleSheet('QLineEdit, QPlainTextEdit { background: #202b3b; color: #f2f6fc; border: 1px solid #526985; border-radius: 6px; padding: 7px; } QLineEdit:focus, QPlainTextEdit:focus { border-color: #72e0bd; }')

    def report(self):
        return make_report(self.email.text(), self.description.toPlainText(), self.diagnostics, self.report_id)

    def collect(self):
        try:
            if self.collector is None:
                raise RuntimeError('Diagnostics provider unavailable')
            self.diagnostics = self.collector()
        except Exception:
            self.status.setText('Не вдалося зібрати діагностику. Спробуйте ще раз.')
            return
        self.collect_button.setText('Прибрати діагностику')
        self.collect_hint.setText('Технічні дані додано. Натисніть, щоб прибрати.')
        self.status.setText('Діагностику додано до звіту. Дані описують стан на момент збору.')

    def toggle_diagnostics(self):
        if self.diagnostics is None:
            self.collect()
        else:
            self.remove_diagnostics()

    def remove_diagnostics(self):
        self.diagnostics = None
        self.collect_button.setText('Зібрати діагностику')
        self.collect_hint.setText('Додає технічні дані. Необов’язково, але бажано.')
        self.status.setText('Діагностику прибрано. Можна надіслати лише опис проблеми.')

    def set_sending(self, sending):
        for widget in (self.email, self.description, self.collect_button, self.send_button):
            widget.setEnabled(not sending)
        self.send_button.setText('Надсилання…' if sending else 'Відправити звіт')

    def send(self):
        if self.client.reply is not None:
            return
        report = self.report()
        error = validate_report(report)
        if error:
            self.status.setText(error)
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
        self.status.setText('Надсилаємо звіт…')
        self.client.send(report)

    def sent(self, success, message):
        self.set_sending(False)
        if not success:
            self.status.setText(message)
            return
        self.pending_report = None
        self.report_id = str(uuid.uuid4())
        self.description.clear()
        self.email.clear()
        self.remove_diagnostics()
        self.status.setText(f'Дякуємо! Звіт отримано. Номер: {message}')
