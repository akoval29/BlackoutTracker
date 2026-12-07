# BlackoutTracker Firebase layout

All primary HTTP functions run in `niderlands-3bd21`, region `europe-west1`.
All BT server data lives in the `(default)` Firestore database of `niderlands-3bd21`:

| Function | Collection in Niderlands |
| --- | --- |
| `BTGetPowerSchedules` | `bt_power_cache` |
| `BTGetAirAlerts` and legacy `getAirAlerts` | `bt_air_alerts_cache` |
| `BTSubmitBugReport` | `bt_bug_reports`, `bt_bug_report_limits` |

The Niderlands functions use `bt-backend@niderlands-3bd21.iam.gserviceaccount.com`.
It has `roles/datastore.user` in Niderlands and secret accessor bindings on only
`BT_LAPKA_API_KEY` and `ALERTS_IN_UA_TOKEN` in Niderlands. The Admin SDK uses
Application Default Credentials with an explicit Niderlands project ID; no
service-account key file is created or distributed. IAM applies to server
Firestore access; client Security Rules have not been changed.

The old `submitBlackoutBugReport` endpoint in Portfolio stays available to old
desktop builds and writes the same Niderlands report collections using the dedicated
`bt-report-compat@portfolio-8227c.iam.gserviceaccount.com` service account. This
account has `roles/datastore.user` in Niderlands only for the compatibility period. It is the temporary
compatibility exception to the functions-in-Niderlands layout. `getAirAlerts`
keeps its current public URL for old clients; desktop 1.6.0 uses `BTGetAirAlerts`.
Both alert functions share one country cache and lease.

`tools/migrate_bt_caches.py` copies and verifies cache/report documents from Portfolio into Niderlands, retains
existing reports, updates cache documents only with a newer successful-fetch
snapshot and an update-time precondition, rejects subcollections, and retains originals. Migration
backups are local ignored files under `build/`. Legacy collections in both
projects remain rollback copies, not active storage for the updated handlers.
Do not rerun an older deployed backend source against legacy collections.

The primary BT runtime account no longer needs Firestore access in Portfolio.
A future Portfolio analytics interface should receive its own read-only identity
(or a scoped read API) to Niderlands; it is not provisioned by this migration.
Read-only access should be granted when that interface is implemented.
