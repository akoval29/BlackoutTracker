"""Offline Alerts.in.ua territory directory, independent of power schedules."""
import json
from pathlib import Path

_path = Path(__file__).resolve().parent.parent / 'assets' / 'alerts-locations.json'
LOCATIONS = {row['uid']: row for row in json.loads(_path.read_text(encoding='utf-8'))['locations']}


def children(parent=None):
    return sorted((r for r in LOCATIONS.values() if r['parent'] == parent), key=lambda r: r['name'])


def location_path(uid):
    result = []
    while isinstance(uid, str) and uid in LOCATIONS:
        result.insert(0, uid)
        uid = LOCATIONS[uid]['parent']
    return result
