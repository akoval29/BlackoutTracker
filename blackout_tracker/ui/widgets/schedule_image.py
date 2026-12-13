"""Draw a shareable schedule locally, independently of the window and its scroll position."""
from datetime import date

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter

from blackout_tracker.core.resources import ASSETS_DIRECTORY
from blackout_tracker.power.regions import REGIONS, operators_for
from blackout_tracker.power.schedule import KYIV_TIMEZONE, format_time, parse_timestamp


COLORS = {'on': '#68e0bd', 'off': '#ff878b', 'maybe': '#ffcc79'}
LABELS = {'on': 'Зі світлом', 'off': 'Без світла', 'maybe': 'Можливі'}
WEEKDAYS = ('Понеділок', 'Вівторок', 'Середа', 'Четвер', 'П’ятниця', 'Субота', 'Неділя')


def totals(segments):
    if not segments:
        return {}
    minutes = {'on': 0, 'off': 0}
    for start, end, kind in segments:
        minutes[kind] = minutes.get(kind, 0) + end - start
    return minutes


def duration(minutes):
    hours, rest = divmod(minutes, 60)
    if not rest:
        return f'{hours} год'
    return f'{hours} год {rest} хв' if hours else f'{rest} хв'


def schedule_image(schedule, days, *, stale=False):
    """days contains the displayed dates and their complete, unscrolled segments."""
    region = schedule.get('region')
    operators = operators_for(region)
    operator = next((op['name'] for op in operators if op['key'] == schedule.get('operator')), '')
    emergency = any(day['status'] == 'emergency' for day, _ in days)
    notices = []
    if emergency:
        notices.append('Діють екстрені відключення. План може не діяти.')
    if stale:
        notices.append('Збережений графік. Дані можуть бути застарілими.')
    top = 104 + (26 if operator else 0) + 36 * len(notices)
    heights = [150 + 36 * len(parts) if parts else 94 for _, parts in days]
    height = top + sum(h + 14 for h in heights) + 36
    image = QImage(1080, 2 * height, QImage.Format.Format_RGB32)
    with QPainter(image) as p:
        p.scale(2, 2)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        gradient = QLinearGradient(0, 0, 540, height)
        gradient.setColorAt(0, QColor('#23374c'))
        gradient.setColorAt(1, QColor('#101d2c'))
        p.fillRect(0, 0, 540, height, gradient)

        def box(x, y, w, h, color, radius=6):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)

        def text(x, y, w, value, size=16, color='#f2f7ff', bold=False, right=False):
            font = QFont('Segoe UI')
            font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
            font.setPixelSize(size)
            p.setFont(font)
            while size > 10 and p.fontMetrics().horizontalAdvance(value) > w:
                size -= 1
                font.setPixelSize(size)
                p.setFont(font)
            p.setPen(QColor(color))
            align = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
            p.drawText(QRectF(x, y, w, 32), align | Qt.AlignmentFlag.AlignVCenter, value)

        muted = '#b9cde2'
        p.drawImage(QRectF(24, 20, 30, 30), QImage(str(ASSETS_DIRECTORY / 'app-icon.png')))
        text(63, 19, 220, 'BlackoutTracker', 18, bold=True)
        text(301, 19, 215, 'Графік відключень', 15, muted, right=True)
        text(24, 58, 340, REGIONS.get(region, 'Електропостачання'), 26, bold=True)
        box(376, 57, 140, 36, '#264d50', 12)
        text(388, 59, 116, 'Черга ' + schedule['group'], 19, COLORS['on'], True)
        if operator:
            text(25, 86, 490, operator, 15, muted)
        for i, notice in enumerate(notices):
            y = top - 36 * (len(notices) - i)
            box(20, y, 500, 31, '#463b30')
            text(33, y, 474, notice, 16, COLORS['maybe'], True)

        y = top
        for (day, parts), h in zip(days, heights):
            box(20, y, 500, h, '#293c52', 16)
            when = date.fromisoformat(day['date'])
            text(38, y + 10, 250, WEEKDAYS[when.weekday()], 21, bold=True)
            text(300, y + 10, 202, f'{when:%d.%m.%Y}', 18, muted, right=True)
            if not parts:
                text(38, y + 45, 460, 'Плановий графік недоступний', 17, COLORS['maybe'])
                y += h + 14
                continue
            for start, end, kind in parts:
                x = 38 + 464 * start / 1440
                width = 464 * (end - start) / 1440
                box(x, y + 54, max(1, width - 1.5), 10, COLORS[kind], 2)
            for i, (start, end, kind) in enumerate(parts):
                row = y + 74 + i * 36
                box(39, row + 11, 10, 10, COLORS[kind], 5)
                text(61, row, 155, f'{format_time(start)} – {format_time(end)}', 19, bold=True)
                state = {'on': 'За планом є світло', 'off': 'Відключення', 'maybe': 'Можливе відключення'}[kind]
                text(222, row, 191, state, 16, COLORS[kind])
                text(406, row, 96, duration(end - start), 15, muted, right=True)
            values = totals(parts)
            width = 464 / len(values)
            for i, (kind, minutes) in enumerate(values.items()):
                x = 38 + i * width
                box(x, y + h - 63, width - 4, 52, '#1e3044', 8)
                text(x + 12, y + h - 66, width - 25, LABELS[kind], 14, muted)
                prefix = '≈ ' if day['status'] == 'emergency' else ''
                text(x + 12, y + h - 44, width - 25, prefix + duration(minutes), 18, COLORS[kind], True)
            y += h + 14
        updated = schedule.get('updated')
        if updated:
            stamp = parse_timestamp(updated).astimezone(KYIV_TIMEZONE)
            text(24, y - 6, 318, f'Графік від {stamp:%d.%m.%Y о %H:%M}', 15, muted)
        text(345, y - 6, 171, 'Час за Києвом', 15, muted, right=True)
    return image
