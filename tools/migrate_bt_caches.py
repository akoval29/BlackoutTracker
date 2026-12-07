"""Copy BT data to Niderlands with bt_ prefixes; retain originals for rollback.

Run with --execute after reviewing the dry run. Uses existing gcloud credentials.
Never prints document contents or access tokens. Existing reports are retained;
cache snapshots are replaced only by a newer successful fetch, with a precondition.
"""
import argparse
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

PROJECT = 'niderlands-3bd21'
MAPPING = {
    ('portfolio-8227c', 'bt_air_alerts_cache'): 'bt_air_alerts_cache',
    ('portfolio-8227c', 'bt_power_cache'): 'bt_power_cache',
    ('portfolio-8227c', 'bt_bug_reports'): 'bt_bug_reports',
    ('portfolio-8227c', 'bt_bug_report_limits'): 'bt_bug_report_limits',
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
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
    for (source_project, source), target in MAPPING.items():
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
        print(f'{source_project}/{source} -> {PROJECT}/{target}: {len(docs)} document(s)')
    if not args.execute:
        return
    backup = Path('build') / ('bt-cache-backup-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    backup.write_text(json.dumps(snapshots), encoding='utf-8')
    for source, docs in snapshots.items():
        target_collection = MAPPING[tuple(source.split('/'))]
        for doc in docs:
            target = root + '/' + target_collection + '/' + doc['name'].rsplit('/', 1)[1]
            precondition = {'exists': False}
            try:
                existing = request('https://firestore.googleapis.com/v1/' + target)
            except HTTPError as error:
                if error.code != 404:
                    raise
            else:
                def fetched_at(item):
                    value = item.get('fields', {}).get('fetchedAt', {})
                    return float(value.get('integerValue', value.get('doubleValue', 0)))
                if target_collection not in ('bt_air_alerts_cache', 'bt_power_cache') or fetched_at(doc) <= fetched_at(existing):
                    print(target_collection + ': existing target retained')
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
