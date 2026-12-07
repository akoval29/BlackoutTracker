"""Power catalogue and mapping from the shared alert location hierarchy."""
import json
from pathlib import Path
from blackout_tracker.alert_locations import location_path

CATALOGUE = json.loads((Path(__file__).resolve().parent.parent / 'assets' / 'power-regions.json').read_text(encoding='utf-8'))
DEFAULT_REGION = 'kyiv-region'
REGIONS = {r['id']: r['name'] for r in CATALOGUE}
GROUPS = [f'{a}.{b}' for a in range(1, 7) for b in (1, 2)]


def region_for_location(uid):
    path = location_path(uid)
    return next((r['id'] for r in CATALOGUE if path and r['alertUid'] == path[0]), None)


def location_for_region(region):
    return next((r['alertUid'] for r in CATALOGUE if r['id'] == region), None)


def operators_for(region):
    return next((r['operators'] for r in CATALOGUE if r['id'] == region), [])


def default_operator(region):
    return next((r['defaultOperator'] for r in CATALOGUE if r['id'] == region), '')


def groups_for(region, operator=None):
    key = operator or default_operator(region)
    return next((list(o['queues']) for o in operators_for(region) if o['key'] == key), [])


def valid_group(region, group, operator=None):
    groups = groups_for(region, operator)
    return group if group in groups else ''
