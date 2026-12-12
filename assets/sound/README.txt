Notification introduction sounds

catalog.json contains stable IDs, Ukrainian labels, source filenames, durations
and SHA-256 checksums. Files are user-trimmed MP3 exports; per-file sample rates and channels are in the catalog.
Original downloaded files were removed after conversion verification, as requested.
Replaced with the user-trimmed exports from assets/trimmed. No re-encoding or loudness normalization was applied; previous sound files were overwritten without backups.

The audio_intro preference accepts a catalog ID, attention (localized spoken
intro), or none (voice only). Default: pop. Retired choices fall back to this default.
Catalog IDs remain stable when display names or files change. The player replaces existing
attention fragments once per complete announcement, preserving queue guards,
cancellation tags and completion callbacks. Standalone intro previews bypass
this replacement. The global silent language mode still suppresses playback.
