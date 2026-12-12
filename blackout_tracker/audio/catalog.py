"""Resolve notification audio assets and recipes without a Qt dependency."""
from functools import lru_cache
import json
from pathlib import Path
from blackout_tracker.core.resources import ASSETS_DIRECTORY

AUDIO_DIRECTORY = ASSETS_DIRECTORY / 'audio'
SOUND_DIRECTORY = ASSETS_DIRECTORY / 'sound'


@lru_cache(maxsize=1)
def _intro_catalog():
    return json.loads((SOUND_DIRECTORY / 'catalog.json').read_text(encoding='utf-8'))


@lru_cache(maxsize=1)
def intro_options():
    catalog = _intro_catalog()
    return {'none': 'Нічого', 'attention': 'Увага.', **{s['id']: s['label'] for s in catalog['sounds']}}


def intro_paths(ident='message', language='ua'):
    if ident == 'none':
        return []
    if ident == 'attention':
        return message_paths('common.attention', language, False)
    catalog = _intro_catalog()
    sound = next((s for s in catalog['sounds'] if s['id'] == ident), None)
    if sound is None:
        raise ValueError('Unknown intro sound')
    root = SOUND_DIRECTORY.resolve()
    path = (root / sound['path']).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() != '.mp3':
        raise ValueError('Invalid intro sound path')
    if not path.is_file():
        raise FileNotFoundError(path)
    return [path]


@lru_cache(maxsize=1)
def _attention_paths():
    return frozenset(path for lang in ('ua', 'en', 'de')
                     for path in message_paths('common.attention', lang, False))


def with_notification_intro(paths, ident, language):
    paths = list(paths)
    if not paths:
        return []
    attention = _attention_paths()
    body = [p for p in paths if Path(p).resolve() not in attention]
    return intro_paths(ident, language) + body


@lru_cache(maxsize=1)
def fragment_pause_ms():
    return json.loads((AUDIO_DIRECTORY / 'scenarios.json').read_text(encoding='utf-8'))['pauseBetweenFragmentsMs']


@lru_cache(maxsize=1)
def load_registry():
    registry = json.loads((AUDIO_DIRECTORY / 'registry.json').read_text(encoding='utf-8'))
    if registry['schemaVersion'] not in (1, 2):
        raise ValueError('Unsupported audio registry version')
    return registry


def message_paths(message_id, language='ua', include_intro=True, enabled_fragments=None):
    """Resolve the whole sequence before queueing; never play half a request."""
    registry = load_registry()
    language = {'uk': 'ua', **{v: k for k, v in registry['localeMap'].items()}}.get(language, language)
    if language not in registry['languages']:
        raise ValueError(f'Unsupported audio language: {language}')
    entries = {**registry.get('fragments', {}), **registry['messages']}
    message = entries[message_id]
    ids = ([message['introId']] if include_intro and message.get('introId') else []) + [message_id]
    root = AUDIO_DIRECTORY.resolve()
    paths = []

    def resolve(ident, ancestors=()):
        if ident in ancestors:
            raise ValueError('Cyclic audio recipe')
        entry = entries[ident]
        if enabled_fragments is not None and enabled_fragments.get(ident, True) is False:
            return
        translation = entry['translations'].get(language)
        if translation is None:
            raise ValueError(f'Audio language unavailable for {ident}: {language}')
        fragments = translation.get('fragmentIds', entry.get('fragmentIds'))
        if fragments is not None:
            if not fragments:
                raise ValueError('Empty audio recipe')
            for fragment in fragments:
                resolve(fragment, (*ancestors, ident))
            return
        path = (root / translation['path']).resolve()
        if not path.is_relative_to(root) or path.suffix.lower() != '.mp3':
            raise ValueError('Invalid audio path')
        if not path.is_file():
            raise FileNotFoundError(path)
        paths.append(path)
    for ident in ids:
        resolve(ident)
    return paths


@lru_cache(maxsize=1)
def audio_texts():
    registry = load_registry()
    result = {}
    for entry in {**registry.get('fragments', {}), **registry['messages']}.values():
        translations = entry.get('translations', {})
        text = translations.get('ua', {}).get('text', '')
        for translation in translations.values():
            if translation.get('path'):
                result[str((AUDIO_DIRECTORY / translation['path']).resolve())] = text
    return result

