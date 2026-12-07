# Air alerts client

The desktop client uses `https://europe-west1-niderlands-3bd21.cloudfunctions.net/BTGetAirAlerts`.

The deployed handler source is preserved in `firebase/air-alerts`. Its shared
Firestore cache is `bt_air_alerts_cache/current` in `niderlands-3bd21`. It was
recovered from the deployed source; the handler logic is unchanged, with an explicit
Niderlands Firestore app and the dedicated BT runtime service account. The old
`blackout-alerts-cache/current` document is retained as a rollback copy and is
not used by the current handler. Since version 1.6.0, the desktop uses
`BTGetAirAlerts`. The old `getAirAlerts` URL remains available for older builds.
Both handlers share the same Firestore cache and lease, so client versions do not
create separate upstream polling loops.

Deploy the new alert function independently; do not delete the old one:

```powershell
gcloud functions deploy BTGetAirAlerts --gen2 --region=europe-west1 --project=niderlands-3bd21 --runtime=nodejs22 --entry-point=BTGetAirAlerts --source=firebase/air-alerts --service-account=bt-backend@niderlands-3bd21.iam.gserviceaccount.com --trigger-http --allow-unauthenticated --set-secrets=ALERTS_IN_UA_TOKEN=ALERTS_IN_UA_TOKEN:latest --memory=256MiB --cpu=1 --timeout=30s --max-instances=3 --concurrency=40 --quiet
```

`tools/migrate_bt_caches.py` previews the four BT collection copies from Portfolio into Niderlands; `--execute` copies
missing reports and verifies their fields. Cache documents may be refreshed only
from a newer successful snapshot with an update-time precondition; originals are retained.
Other collections in both shared projects are outside this migration.
`BT_AIR_ALERTS_URL` optionally overrides this URL (empty disables the connection).
Automatic polling is on by default and can be disabled independently in Updates;
the manual refresh button remains available. The selected UID is sent as `?uid=...`.
No provider token is sent. Provider hosts and redirects are rejected.
The server filters the shared country-wide cache into schema 3 responses containing
`locationUid`, one top-level region and relevant ancestor/descendant alerts.
The desktop validates the scope before using it. With no selection it makes no requests.
Changing selection discards cached responses and validators, and rejects late old replies.
No per-user location or request documents are written to Firestore; ordinary cloud
request logs may include the UID in the URL, as authorized by the owner.
Do not configure the provider API URL here.

The client requests gzip. The server compresses when beneficial and supplies a weak
ETag for the scoped content excluding fetchedAt. If content is unchanged AND fresh
and complete, it returns 304 with X-Alerts-Fetched-At. The client reuses only a cached
body for the same UID and ETag, updating its freshness timestamp from this header.
Stale/incomplete responses never return 304. Responses expire locally after 30 seconds
even without further requests. This reduces payload bytes, not Firestore read counts.
Legacy requests without uid still receive the full schema 2 response for compatibility.

Current UI shows selection required, server not configured, unavailable, stale,
active, clear and partial territory states. Initial active data produces one
notification; initial clear data is silent. Errors retain the last confirmed
active state and cannot generate all-clear. A different location resets the
transition baseline. Audio is opt-in in Sound settings; toast settings remain
independent. The client handles air_raid only, not other threat categories.
Test fixtures are only used by tests, never as live desktop data.

## Provider conditions checked 2026-11-30

Source: https://devs.alerts.in.ua/

- Public services must proxy requests and keep the token secret on the server.
- Soft limit: 8–10 requests/minute/IP; hard limit: 12. Excessive daily traffic
  may also cause blocking; do not treat staying below the minute limit as a guarantee.
- The existing backend shares a Firestore cache/lease and makes two sequential
  upstream calls per refresh, at least 30 seconds apart between refreshes
  (approximately four upstream requests/minute under continuous demand).
- Backend already backs off on errors and honors Retry-After, with a longer
  pause for 401/403. Desktop polls our proxy every 15 seconds, never the provider.
- If-Modified-Since/Last-Modified is a supported optimization, not currently
  implemented by the backend. Review daily traffic before deployment.
- API is not for critical infrastructure; source updates may be delayed.
  Unknown/stale data must never imply safety or all-clear.

The alert handler is deployed independently as `BTGetAirAlerts`, alongside legacy `getAirAlerts` in niderlands-3bd21.
The provider token is bound through Secret Manager `ALERTS_IN_UA_TOKEN`;
the local token file is never bundled with the executable.

Initial production verification on 2026-11-30: schema 2, 27 regions, detailed alerts;
back-to-back requests reused fetchedAt from the shared cache. Live city-only UIDs
not in the directory are scoped through location_oblast_uid (which can reference
a hromada). Broader selections show partial status; unknown ancestry remains
unavailable. Conflicting compact/detail data never yields all-clear.
Run the packaged executable with `--air-alerts-self-test <report.json>` for a
read-only HTTPS check without user settings, toast notifications or audio.
