"""Import the approved Ukrainian Respeecher recordings (no source deletion)."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    registry_path = ROOT / 'assets/audio/registry.json'
    registry = json.loads(registry_path.read_text(encoding='utf-8'))
    config_path = ROOT / 'assets/audio/scenarios.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    texts = {
        'v2.common.attention': 'Увага.',
        'v2.alert.air_raid': 'Повітряна тривога.',
        'v2.alert.yellow_level': 'Жовтий рівень загрози.',
        'v2.alert.changed_to_yellow': 'Рівень загрози змінено на жовтий.',
        'v2.alert.partial_region': 'Повітряна тривога у Вашій частині області.',
        'v2.alert.district': 'Повітряна тривога у Вашому районі.',
        'v2.alert.community': 'Повітряна тривога у Вашій громаді.',
        'v2.instruction.shelter': 'Прямуйте в укриття.',
        'v2.activity.mig31k_takeoff': 'Повідомлено про зліт літака міг 31 К',
        'v2.alert.air_raid_ended': 'Відбій повітряної тривоги.',
        'v2.alert.warning_lifted': 'Попередження про повітряну небезпеку знято',
        'power.outage_in_5_minutes': "Планове відключення електрики через п'ять хвилин.",
        'power.outage_in_10_minutes': 'Планове відключення електрики через десять хвилин.',
        'power.schedule_changed': 'Графік відключень електрики змінився.',
        'data.alerts_unavailable': 'Дані про тривоги тимчасово недоступні.',
        'data.alerts_outdated': 'Дані про тривоги застаріли.',
        'app.updated': 'Блекаут Трекер оновлено',
    }
    additions = {
        'v2.alert.possible_danger': 'Попередження про можливу повітряну небезпеку.',
        'v2.alert.warning_remains': 'Попередження про небезпеку залишається чинним.',
        'v2.data.status_unconfirmed': 'Поточний статус не підтверджено.',
        'network.connection_lost': 'Інтернет-з’єднання втрачено.',
        'network.connection_restored': 'Інтернет-з’єднання відновлено.',
    }
    for ident, text in additions.items():
        target = registry['fragments'] if ident.startswith('v2.') else registry['messages']
        target[ident] = {'category': ident.removeprefix('v2.').split('.')[0],
                         'introId': 'common.attention' if ident.startswith('network.') else None,
                         'translations': {'ua': {'text': text, 'path': 'ua/' + ident.replace('.', '_') + '.mp3'}}}
    entries = {**registry['fragments'], **registry['messages']}
    aliases = {'v2.instruction.shelter': 'Прямуйте в укриття!',
               'v2.alert.warning_lifted': 'Попередження про небезпеку знято'}
    jobs = []
    for ident, entry in entries.items():
        translation = entry['translations']['ua']
        if 'path' not in translation:
            continue
        text = texts.get(ident, translation['text'])
        source = args.source / (aliases.get(ident, text) + '.wav')
        if not source.is_file():
            raise FileNotFoundError(source)
        jobs.append((source, ROOT / 'assets/audio' / translation['path'], translation, text))
    assert len(jobs) == 44, len(jobs)
    for source, destination, translation, text in jobs:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(source), '-map_metadata', '-1',
                        '-codec:a', 'libmp3lame', '-b:a', '192k', str(destination)], check=True)
        probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                                   '-show_format', '-of', 'json', str(destination)]))
        stream = probe['streams'][0]
        translation.update(text=text, durationSeconds=round(float(probe['format']['duration']), 3),
                           bytes=destination.stat().st_size, sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),
                           codec=stream['codec_name'], sampleRate=int(stream['sample_rate']), channels=stream['channels'])
    # Localized recipes keep existing English/German recordings and sequences intact.
    for message, first, extra in [
        ('alert.yellow_level', 'v2.alert.yellow_level', 'v2.alert.possible_danger'),
        ('alert.level_changed_to_yellow', 'v2.alert.changed_to_yellow', 'v2.alert.warning_remains'),
    ]:
        entry = registry['messages'][message]
        sequence = list(entry['fragmentIds'])
        sequence.insert(sequence.index(first) + 1, extra)
        entry['translations']['ua']['fragmentIds'] = sequence
    registry['messages']['alert.partial_region']['translations']['ua']['fragmentIds'] = [
        'v2.alert.possible_danger', 'v2.instruction.check_local_status']
    # The shortened data recordings become pieces of the original complete notices.
    for message, extra in [('data.alerts_unavailable', []),
                           ('data.alerts_outdated', ['v2.data.status_unconfirmed'])]:
        entry = registry['messages'][message]
        ident = 'v2.' + message
        if 'path' in entry['translations']['ua']:
            registry['fragments'][ident] = {'category': 'data', 'translations': {'ua': dict(entry['translations']['ua'])}}
        entry['translations']['ua'] = {'fragmentIds': [ident, *extra, 'v2.instruction.official_updates']}
    entries = {**registry['fragments'], **registry['messages']}
    for entry in registry['messages'].values():
        local = entry['translations']['ua']
        sequence = local.get('fragmentIds', entry.get('fragmentIds'))
        if sequence:
            local['text'] = ' '.join(entries[i]['translations']['ua']['text'] for i in sequence)
    for scenario in config['scenarios']:
        sequence = [dict(item) for item in scenario['sequence']]
        extra = {'yellow_started': 'v2.alert.possible_danger',
                 'changed_to_yellow': 'v2.alert.warning_remains'}.get(scenario['id'])
        if extra:
            sequence.insert(2, {'fragmentId': extra})
        if scenario['id'] == 'partial_region':
            sequence[1] = {'fragmentId': 'v2.alert.possible_danger'}
        if sequence != scenario['sequence']:
            scenario['sequenceByLanguage'] = {'ua': sequence}
    registry['ukrainianVoice'] = {'provider': 'Respeecher', 'updatedOn': '2026-12-07',
                                  'recordings': 44, 'textSource': 'Затверджені користувачем репліки'}
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Imported {len(jobs)} Ukrainian recordings')


if __name__ == '__main__':
    main()
