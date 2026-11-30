"""Convert the public Alerts.in.ua directory CSV to our bundled snapshot."""
import csv
import json
import sys
from pathlib import Path

SOURCE = 'https://docs.google.com/spreadsheets/d/1XnTOzcPHd1LZUrarR1Fk43FUyl8Ae6a6M7pcwDRjNdA/edit'


def convert(path):
    locations = []
    oblast = raion = None
    types = {'Область': 'oblast', 'Район': 'raion', 'Громада': 'hromada',
             'Місто з спеціальним статусом': 'city'}
    with open(path, encoding='utf-8-sig', newline='') as stream:
        for row in csv.reader(stream):
            if not row or not row[0].strip().isdigit():
                continue
            uid, name, kind = row[0].strip(), row[1].strip(), types[row[2].strip()]
            parent = None
            if kind == 'oblast':
                oblast, raion = uid, None
            elif kind == 'raion':
                # The source puts Crimea's standalone row inside the Volyn block.
                # These four districts belong to Volyn: voladm.gov.ua/article/pasport-oblasti/
                if uid in ('38', '39', '40', '41'):
                    oblast = '8'
                parent, raion = oblast, uid
            elif kind == 'hromada':
                parent = raion
            locations.append(dict(uid=uid, name=name, type=kind, parent=parent))
    ids = {r['uid'] for r in locations}
    assert len(ids) == len(locations), 'Duplicate UID'
    assert all(r['parent'] in ids for r in locations if r['type'] in ('raion', 'hromada'))
    assert sum(r['type'] in ('oblast', 'city') for r in locations) == 27
    return {'schemaVersion': 1, 'source': SOURCE, 'retrievedOn': '2026-11-30', 'locations': locations}


if __name__ == '__main__':
    data = convert(sys.argv[1])
    Path('assets/alerts-locations.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"Imported {len(data['locations'])} locations")
