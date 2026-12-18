"""Import downloaded EN/DE lesson audio, rejecting ambiguous TTS filenames."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def tts_name(text):
    return re.sub(r'\s+', '-', re.sub(r'[^a-z0-9а-яіїє\s]', '', text.lower()))[:30] + '.aac'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('--corrections', type=Path)
    args = parser.parse_args()
    registry_path = ROOT / 'assets/audio/registry.json'
    registry = json.loads(registry_path.read_text(encoding='utf-8'))
    before_ua = {ident: entry['translations']['ua'].copy()
                 for kind in ('fragments', 'messages') for ident, entry in registry[kind].items()}
    requests = json.loads((ROOT / 'docs/notification-review/voice-recording-en-de.json').read_text(encoding='utf-8'))['записи']
    corrections = {'power.outage_in_5_minutes': 'In five minutes, a scheduled power outage will begin.',
                   'power.outage_in_10_minutes': 'In ten minutes, a scheduled power outage will begin.'}
    entries = {**registry['fragments'], **registry['messages']}
    jobs, pending = [], []
    for row in requests:
        ident = row['id']
        for lang in ('en', 'de'):
            text = row[lang]['текст']
            folder = args.source / lang
            if lang == 'en' and ident in corrections:
                if args.corrections is None:
                    pending.append({'id': ident, 'language': lang, 'reason': 'TTS filename collision; previous recording retained'})
                    continue
                folder, text = args.corrections, corrections[ident]
            source = folder / tts_name(text)
            if not source.is_file():
                raise FileNotFoundError(source)
            destination = ROOT / 'assets/audio' / lang / Path(entries[ident]['translations']['ua']['path']).name
            jobs.append((ident, lang, text, source, destination))
    assert len({str(job[3].resolve()) for job in jobs}) == len(jobs), 'Duplicate source assignment'
    # Convert and validate every result in staging before replacing any live asset.
    stage = args.source / 'converted'
    stage.mkdir(parents=True, exist_ok=True)
    for ident, lang, text, source, destination in jobs:
        converted = stage / (lang + '_' + destination.name)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(source), '-map_metadata', '-1',
                        '-codec:a', 'libmp3lame', '-b:a', '128k', str(converted)], check=True)
        probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                                   '-show_format', '-of', 'json', str(converted)]))
        stream = probe['streams'][0]
        payload = converted.read_bytes()
        entries[ident]['translations'][lang] = {
            'text': text, 'path': f'{lang}/{destination.name}',
            'durationSeconds': round(float(probe['format']['duration']), 3),
            'bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest(),
            'codec': stream['codec_name'], 'sampleRate': int(stream['sample_rate']), 'channels': stream['channels']}
    for ident, lang, text, source, destination in jobs:
        destination.write_bytes((stage / (lang + '_' + destination.name)).read_bytes())
    # All languages now use the same modular recipe as Ukrainian. Replace legacy
    # full data-notice paths with recipes pointing to the newly shortened files.
    for entry in registry['messages'].values():
        recipe = entry['translations']['ua'].get('fragmentIds', entry.get('fragmentIds'))
        if recipe:
            entry['fragmentIds'] = list(recipe)
            for lang in ('en', 'de'):
                entry['translations'][lang] = {
                    'text': ' '.join(entries[ident]['translations'][lang]['text'] for ident in recipe)}
    config_path = ROOT / 'assets/audio/scenarios.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    for scenario in config['scenarios']:
        sequence = scenario.get('sequenceByLanguage', {}).get('ua')
        if sequence is not None:
            scenario['sequence'] = sequence
            del scenario['sequenceByLanguage']
    assert before_ua == {ident: entry['translations']['ua'] for kind in ('fragments', 'messages')
                         for ident, entry in registry[kind].items()}
    registry['translatedVoiceUpdate'] = {'lesson': '10.10.10', 'languages': ['en', 'de'],
                                        'importedRecordings': len(jobs), 'pending': pending}
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Imported {len(jobs)} recordings; pending {len(pending)}')


if __name__ == '__main__':
    main()
