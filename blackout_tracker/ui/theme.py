"""Shared colors and control appearance for the desktop interface."""
APP_STYLESHEET = '''
QWidget { background: #202b3b; color: #f2f6fc; font-family: "Segoe UI"; font-size: 14px; }
QLabel { background: transparent; }
QLineEdit, QAbstractSpinBox, QComboBox, QTextEdit, QPlainTextEdit, QCheckBox, QRadioButton, QSlider { outline: none; }
QFrame#card { background: #2a384b; border: 1px solid #51657f; border-radius: 14px; }
BUTTON_SURFACES
QComboBox, QSpinBox {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #1e2a3b, stop:0.16 #2b3b50, stop:0.75 #32465f, stop:1 #384d67);
    padding: 9px 10px; border: 1px solid #526985;
    border-top-color: #172333; border-bottom-color: #7186a0; border-radius: 7px;
    selection-background-color: #56799d;
}
QComboBox:hover, QSpinBox:hover { border-left-color: #8ba5c6; border-right-color: #8ba5c6; }
QComboBox::drop-down { border: none; width: 0px; background: transparent; }
QComboBox::down-arrow { image: none; width: 0px; height: 0px; }
QComboBox QAbstractItemView { background: #2b394c; selection-background-color: #4a6483; border: 1px solid #60758f; }
QSpinBox { padding: 2px 4px; min-height: 26px; }
QSpinBox::up-button, QSpinBox::down-button { width: 0px; height: 0px; border: none; }
QSpinBox::up-arrow, QSpinBox::down-arrow { image: none; }
QSpinBox QLineEdit { background: transparent; border: none; padding: 0px; }
QCheckBox { background: transparent; spacing: 7px; }
QCheckBox::indicator { width: 13px; height: 13px; border: 1px solid #7186a0; border-radius: 3px; background: #233044; }
QCheckBox::indicator:checked { background: #78e1c4; border-color: #a2f5de; image: url("CHECKMARK_ASSET"); }
QCheckBox::indicator:hover { border-color: #b5cce8; }
QLabel#muted { color: #c0ccdc; }
QMenu { background: #2b394c; border: 1px solid #60758f; padding: 6px; }
QMenu::item { padding: 8px 20px; }
QMenu::item:selected { background: #4a6483; }
QToolTip { background: #34485f; color: #f2f6fc; border: 1px solid #7186a0; padding: 5px; }
'''

from blackout_tracker.ui.components.styled_button import BUTTON_STYLE
APP_STYLESHEET = APP_STYLESHEET.replace('BUTTON_SURFACES', BUTTON_STYLE)

from blackout_tracker.core.resources import ASSETS_DIRECTORY
APP_STYLESHEET = APP_STYLESHEET.replace('CHECKMARK_ASSET', (ASSETS_DIRECTORY / 'checkmark.svg').as_posix())

DIVIDER_COLOR = '#72e0bd'

WIDGET_SCALE_SLIDER_STYLE = '''
QSlider { background: transparent; min-height: 30px; }
QSlider::groove:horizontal {
    height: 8px; border: 1px solid #172333; border-radius: 4px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #162131, stop:1 #354960);
    margin: 0px 10px;
}
QSlider::sub-page:horizontal {
    border: 1px solid #497f79; border-radius: 4px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #39786d, stop:1 #72e0bd);
}
QSlider::handle:horizontal {
    width: 18px; margin: -6px -1px; border-radius: 10px;
    border: 1px solid #a2f5de;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #c7ffeb, stop:0.45 #78e1c4, stop:1 #419b87);
}
QSlider::handle:horizontal:hover { background: #a2f5de; border-color: #e1fff4; }
QSlider::handle:horizontal:pressed { background: #4fbea0; border: 2px solid #d5fff0; }
QSlider::sub-page:horizontal:disabled { background: #4a607c; border-color: #526985; }
QSlider::handle:horizontal:disabled { background: #7186a0; border-color: #8ba5c6; }
'''

GRADIENT_DIVIDER_STYLE = (
    'border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, '
    f'stop:0 {DIVIDER_COLOR}, stop:1 rgba(114,224,189,0));'
)

MAIN_CARD_DIVIDER_STYLE = (
    'border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, '
    f'stop:0 rgba(114,224,189,0), stop:0.35 {DIVIDER_COLOR}, '
    f'stop:0.65 {DIVIDER_COLOR}, stop:1 rgba(114,224,189,0));'
)

JOURNAL_SCROLLBAR_STYLE = '''
QScrollBar:vertical { background: #263448; width: 10px; margin: 0px; border-radius: 5px; }
QScrollBar::handle:vertical { background: #7189a6; min-height: 36px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: #9cb8d9; }
QScrollBar::handle:vertical:pressed { background: #bad1ed; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
'''

SETTINGS_HINT_STYLE = 'color: #c0ccdc; font-size: 12px;'
SETTINGS_CAPTION_STYLE = 'color: #c0ccdc; font-size: 11px;'
