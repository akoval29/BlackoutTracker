"""Copy BT snapshots to Portfolio, preserving IDs and refusing report conflicts."""
import argparse
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

PROJECT = 'portfolio-8227c'
COLLECTIONS = ('bt_air_alerts_cache', 'bt_power_cache', 'bt_bug_reports', 'bt_bug_report_limits')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--source-project', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]', args.source_project) or args.source_project == PROJECT:
        parser.error('Specify a distinct source project ID')
    source_project = args.source_project
    gcloud = shutil.which('gcloud.cmd')
    if not gcloud:
        raise RuntimeError('gcloud.cmd is required')
    token = subprocess.run([gcloud, 'auth', 'print-access-token'], capture_output=True,
                           text=True, check=True).stdout.strip()
    root = f'projects/{PROJECT}/databases/(default)/documents'
    base = 'https://firestore.googleapis.com/v1/' + root

    def request(url, body=None):
        return json.load(urlopen(Request(url,
            data=json.dumps(body).encode() if body is not None else None,
            headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}), timeout=40))

    snapshots = {}
    for source in COLLECTIONS:
        source_base = f'https://firestore.googleapis.com/v1/projects/{source_project}/databases/(default)/documents'
        docs, page = [], ''
        while True:
            response = request(source_base + '/' + source + '?pageSize=100&pageToken=' + quote(page))
            docs.extend(response.get('documents', []))
            page = response.get('nextPageToken', '')
            if not page:
                break
        for doc in docs:
            descendants = request('https://firestore.googleapis.com/v1/' + doc['name'] + ':listCollectionIds', {'pageSize': 1})
            if descendants.get('collectionIds'):
                raise RuntimeError('Subcollections require a separate reviewed migration')
        snapshots[source_project + '/' + source] = docs
        print(f'{source_project}/{source} -> {PROJECT}/{source}: {len(docs)} document(s)')
    if not args.execute:
        return
    Path("build").mkdir(exist_ok=True)
    backup = Path('build') / ('bt-cache-backup-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    backup.write_text(json.dumps(snapshots), encoding='utf-8')
    for source, docs in snapshots.items():
        target_collection = source.split('/')[1]
        for doc in docs:
            target = root + '/' + target_collection + '/' + doc['name'].rsplit('/', 1)[1]
            precondition = {'exists': False}
            try:
                existing = request('https://firestore.googleapis.com/v1/' + target)
            except HTTPError as error:
                if error.code != 404:
                    raise
            else:
                if existing.get('fields') == doc.get('fields'):
                    print(target_collection + ': identical')
                    continue
                if target_collection == 'bt_bug_reports':
                    raise RuntimeError('Report conflict, refusing overwrite')
                def order(item):
                    def number(name):
                        value = item['fields'].get(name, {})
                        return int(value.get('integerValue', value.get('doubleValue', 0)))
                    if target_collection == 'bt_bug_report_limits':
                        return number('resetAt'), number('count')
                    return number('fetchedAt'), 0
                if order(doc) <= order(existing):
                    print(target_collection + ': newer destination retained')
                    continue
                precondition = {'updateTime': existing['updateTime']}
            request(base + ':commit', {'writes': [{'update': {'name': target, 'fields': doc.get('fields', {})},
                                                   'currentDocument': precondition}]})
            copied = request('https://firestore.googleapis.com/v1/' + target)
            if copied.get('fields', {}) != doc.get('fields', {}):
                raise RuntimeError('Copy verification failed')
            print(target_collection + ': copied and verified')


if __name__ == '__main__':
    main()
