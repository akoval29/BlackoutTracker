"""Validate the regional wire format before constructing scoped HTTPS equivalents."""
import hashlib
import json
from datetime import datetime, timezone

from blackout_tracker.alerts.locations import LOCATIONS, location_path
from blackout_tracker.alerts.state import timestamp
from blackout_tracker.power.client import parse_power


def iso(stamp):
    return datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def verified(tree, key):
    body, heartbeat = tree[key], tree[key + 'h']
    if not isinstance(body, str) or not isinstance(heartbeat, str):
        raise ValueError('Missing regional data')
    stamp, digest = heartbeat.split('.')
    if not stamp.isascii() or not stamp.isdigit() or len(stamp) != 13:
        raise ValueError('Invalid server time')
    if hashlib.sha256(body.encode()).hexdigest()[:24] != digest:
        raise ValueError('Heartbeat does not match snapshot')
    return int(stamp), json.loads(body)


def scoped_alerts(data, stamp, uid):
    root, status, rows = data
    path = location_path(uid)
    if not path or root != path[0] or status not in ('N', 'R', 'Y', 'P') or not isinstance(rows, list):
        raise ValueError('Invalid alert scope')
    alerts = []
    for row in rows:
        if not isinstance(row, list):
            raise ValueError('Bad alert')
        own, parent, level, start, items = row
        if (not isinstance(own, str) or not own or level not in (None, 'red', 'yellow')
                or not isinstance(items, list)):
            raise ValueError('Bad alert data')
        timestamp(start)
        branch = location_path(own)
        if branch:
            if branch[0] != root:
                raise ValueError('Wrong territory')
            if uid not in branch and own not in path:
                continue
        else:
            branch = location_path(parent)
            if not branch or branch[0] != root:
                raise ValueError('Unknown ancestry')
            if uid not in branch and parent not in path:
                continue
        threats = []
        for item in items:
            if not isinstance(item, list) or len(item) != 2 or not isinstance(item[0], str):
                raise ValueError('Bad threat')
            if item[1] is not None:
                timestamp(item[1])
            threats.append(dict(threat_type=item[0], started_at=item[1]))
        alerts.append(dict(location_uid=own, location_oblast_uid=parent, alert_type='air_raid',
                           alert_level=level, started_at=start, threats=threats))
    return dict(schemaVersion=3, source='alerts.in.ua', locationUid=uid, available=True,
                detailsAvailable=True, stale=False, fetchedAt=iso(stamp), alerts=alerts,
                regions=[dict(name=LOCATIONS[root]['name'], status=status)])


def slots(value):
    if value is None:
        return None
    states = ('on', 'off', 'first-half-off', 'second-half-off')
    if not isinstance(value, str) or len(value) != 24 or set(value) - set('0123'):
        raise ValueError('Bad power slots')
    return [states[int(x)] for x in value]


def scoped_power(data, stamp, region, operator, group):
    scope, day, synced, operators = data
    if scope != region or not isinstance(operators, list):
        raise ValueError('Wrong region')
    [(key, emergency, queues)] = [entry for entry in operators if entry[0] == operator]
    [(ident, today, tomorrow)] = [row for row in queues if row[0] == group]
    result = dict(region=scope, operator=key, date=day, syncedAt=synced, emergency=emergency,
                  stale=False, fetchedAt=iso(stamp),
                  queue=dict(id=ident, todaySlots=slots(today), tomorrowSlots=slots(tomorrow)))
    return parse_power(result, region, group, operator)
