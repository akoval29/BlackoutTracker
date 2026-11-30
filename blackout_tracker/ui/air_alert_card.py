"""Compact alert status card shared by location settings and the main panel."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel


class AirAlertCard(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName('airAlertCard')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        row = QHBoxLayout()
        heading = QLabel('ПОВІТРЯНІ ТРИВОГИ')
        heading.setStyleSheet('color: #b7c7db; font-size: 10px; font-weight: 600;')
        row.addWidget(heading)
        row.addStretch()
        self.badge = QLabel('ОЧІКУВАННЯ')
        row.addWidget(self.badge)
        layout.addLayout(row)
        self.location = QLabel()
        self.location.setWordWrap(True)
        self.location.setTextFormat(Qt.TextFormat.PlainText)
        self.location.setStyleSheet('color: #f2f6fc; font-size: 13px; font-weight: 600;')
        layout.addWidget(self.location)
        self.details = QLabel('Очікуємо дані…')
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.details)
        self.present('unselected', '', 'Оберіть локацію для тривог')

    def present(self, status, location, text):
        caption, color = {
            'active': ('ТРИВОГА', '#ff9b9b'),
            'clear': ('НЕМАЄ ТРИВОГИ', '#86e9cf'),
            'partial': ('ЧАСТКОВО', '#ffd18c'),
            'updating': ('ОНОВЛЕННЯ…', '#b7c7db'),
            'paused': ('ПАУЗА', '#b7c7db'),
            'stale': ('НЕМАЄ ОНОВЛЕНЬ', '#ffd18c'),
            'unavailable': ('НЕМАЄ ДАНИХ', '#b7c7db'),
            'unselected': ('ОБЕРІТЬ ЛОКАЦІЮ', '#b7c7db'),
        }[status]
        self.setStyleSheet('#airAlertCard { background: #26364b; border: 1px solid #4a607c; '
                          f'border-left: 3px solid {color}; border-radius: 8px; }}'
                          '#airAlertCard QLabel { background: transparent; border: none; }')
        self.badge.setText(caption)
        self.badge.setStyleSheet(f'color: {color}; font-size: 10px; font-weight: 700;')
        self.location.setText(location)
        self.location.setVisible(bool(location))
        self.details.setText(text)
        self.details.setStyleSheet('color: #d5dfed; font-size: 12px;')
        self.setAccessibleName(f'Повітряні тривоги. {location}. {text}')
