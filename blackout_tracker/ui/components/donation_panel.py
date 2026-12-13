"""Voluntary support via public payment links. No payment data enters the app."""
from io import BytesIO

import segno
from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QApplication, QBoxLayout, QFrame,
                               QHBoxLayout, QLabel, QVBoxLayout)

from blackout_tracker.ui.components.styled_button import StyledButton


DONATION_URL = 'https://send.monobank.ua/jar/9qZgLEX1zo'


class CopyLinkButton(StyledButton):
    def __init__(self, label, url):
        super().__init__(label)
        self.label = label
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.setText(self.label))
        self.clicked.connect(self.copy_link)
        self.url = url
        self.setToolTip(url)

    def copy_link(self):
        QApplication.clipboard().setText(self.url)
        self.setText('Посилання скопійовано')
        self.timer.start(2000)


class DonationPanel(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('donations')
        self.setStyleSheet('#donations { background: #223247; border-radius: 8px; }'
                           'QLabel { color: #d5dfed; font-size: 12px; }')
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(12, 12, 12, 12)
        self.row.setSpacing(14)
        self.qr = QLabel()
        self.row.addWidget(self.qr, alignment=Qt.AlignmentFlag.AlignCenter)
        layout = QVBoxLayout()
        self.row.addLayout(layout, 1)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        layout.setSpacing(10)
        note = QLabel('Внески зараховуються у гривнях')
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setWordWrap(True)
        note.setStyleSheet('color: #86e9cf; font-size: 13px; font-weight: 600;')
        layout.addWidget(note)
        self.link = QLabel(DONATION_URL)
        self.link.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.link.setWordWrap(True)
        self.link.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.link)
        self.open_button = StyledButton('Відкрити Банку mono')
        self.open_button.clicked.connect(self.open_link)
        layout.addWidget(self.open_button)
        self.copy_button = CopyLinkButton('Скопіювати посилання на Банку', DONATION_URL)
        layout.addWidget(self.copy_button)

        png = BytesIO()
        segno.make_qr(DONATION_URL, error='m').save(png, kind='png', scale=5, border=4)
        pixmap = QPixmap()
        pixmap.loadFromData(png.getvalue(), 'PNG')
        self.qr.setPixmap(pixmap)
        self.qr.setAccessibleName('QR-код гривневої Банки')

    def resizeEvent(self, event):
        self.row.setDirection(QBoxLayout.Direction.TopToBottom if self.width() < 500
                              else QBoxLayout.Direction.LeftToRight)
        super().resizeEvent(event)

    def open_link(self):
        if not QDesktopServices.openUrl(QUrl(DONATION_URL)):
            self.open_button.setText('Скопіюйте посилання нижче')
