from pathlib import Path
import uuid
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QFileDialog
from blackout_tracker.ui.styled_button import StyledButton as QPushButton
from blackout_tracker.bug_report import make_report, report_json
from blackout_tracker.storage import save_json_atomic


class BugReportPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.collector = None
        self.diagnostics = None
        self.report_id = str(uuid.uuid4())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        note = QLabel('Звіт зберігається лише у вибраний вами файл. Надсилання на сервер ще не підключено. Діагностика не містить імені користувача, шляхів, списку програм або знімків екрана.')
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
        self.collect_button = QPushButton('Зібрати діагностику')
        self.collect_button.clicked.connect(self.collect)
        layout.addWidget(self.collect_button)
        self.preview_button = QPushButton('Переглянути звіт')
        self.preview_button.setEnabled(False)
        self.preview_button.clicked.connect(self.toggle_preview)
        layout.addWidget(self.preview_button)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName('Вміст звіту JSON')
        self.preview.setMinimumHeight(180)
        self.preview.hide()
        layout.addWidget(self.preview)
        self.save_button = QPushButton('Зберегти звіт у файл')
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save)
        layout.addWidget(self.save_button)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.setStyleSheet('QLineEdit, QPlainTextEdit { background: #202b3b; color: #f2f6fc; border: 1px solid #526985; border-radius: 6px; padding: 7px; } QLineEdit:focus, QPlainTextEdit:focus { border-color: #72e0bd; }')
        self.email.textChanged.connect(self.refresh_preview)
        self.description.textChanged.connect(self.refresh_preview)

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
        self.preview_button.setEnabled(True)
        self.save_button.setEnabled(True)
        self.refresh_preview()
        self.status.setText('Діагностику підготовлено. Перегляньте звіт перед збереженням. Дані описують стан на момент збору.')

    def refresh_preview(self):
        if self.diagnostics is not None:
            self.preview.setPlainText(report_json(self.report()))

    def toggle_preview(self):
        self.refresh_preview()
        self.preview.setVisible(self.preview.isHidden())
        self.preview_button.setText('Приховати звіт' if not self.preview.isHidden() else 'Переглянути звіт')

    def save(self):
        if not self.description.toPlainText().strip():
            self.status.setText('Опишіть проблему перед збереженням звіту.')
            self.description.setFocus()
            return
        name, _ = QFileDialog.getSaveFileName(self, 'Зберегти звіт',
                                             f'BT-bug-{self.report_id[:8]}.json', 'JSON (*.json)')
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() != '.json':
            path = path.with_suffix('.json')
        try:
            save_json_atomic(path, self.report())
        except OSError:
            self.status.setText('Не вдалося зберегти файл. Оберіть іншу папку.')
            return
        self.status.setText('Звіт збережено. Передайте JSON-файл розробнику. Дані на сервер не надсилалися.')
