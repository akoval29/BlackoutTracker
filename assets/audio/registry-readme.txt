Audio registry for BlackoutTracker

registry.json schema 2: 37 stable message IDs and 30 modular fragment IDs.
All entries have ua/en/de translations. There are 132 physical MP3 files.
Ukrainian recordings were replaced with user-provided Respeecher recordings.
Updated English/German recordings come from lessons 10.10.10 and 10.10.11.
Messages with fragmentIds are ordered recipes; fragment translations own paths.
Resolve all messages through blackout_tracker.audio_catalog.message_paths().
Direct-path messages now use the completed continuation recordings.
Paths are relative to assets/audio, NOT the current working directory.
Example: registry["messages"]["power.outage_in_5_minutes"]["translations"]["ua"]["path"]
returns ua/power_outage_starts_in_5_minutes.mp3.
Resolve with ASSETS_DIRECTORY / "audio" / translation["path"].

Use introId to optionally prepend common.attention in the same language.
Play the introduction once for a grouped sequence, not before every item.
The registry describes audio assets; it does not define alert triggering rules.
The ua key matches the existing JSON; its standard locale is uk-UA.
Text is matched using source JSON and the import manifest. Spoken content has
not been manually verified. Durations and file integrity have been checked.

provenance/ retains source JSON, import metadata and verification reports.
json-backups/ retains the originals from the separate Patcher project.
Playback uses Qt Multimedia and this registry. All audio filenames use .mp3,
matching their MP3 codec (verified with ffprobe).
Current codec, sample rate, duration and SHA256 are recorded per translation.
The original Ukrainian recordings have been replaced; earlier provenance
documents describe historical imports rather than the current audio files.
Use play_message(message_id, language) or play_warning(minutes, language).
Both are called on the Qt application thread; ua is the default language.
Intro and message are queued together and cannot be interleaved.
Portable builds include registry.json, scenarios.json and ua/en/de audio folders.
scenarios.json defines live modular alert recipes and supported threat types.
AirAlertAudio selects confirmed transitions; AudioPlayer serializes fragments
with 300 ms pauses between voice fragments (no programmed pause after the intro) and cancels obsolete tagged alert sequences independently.
retiredPaths lists replaced old MP3s for cleanup in existing portable installs.
The new lesson's 75 files passed filename/text matching, MD5/SHA256 integrity,
MP3 codec and positive-duration checks. This is not a listening transcription.
Continuation JSONs and their ID mapping are in docs/audio-modular.
