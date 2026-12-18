# BlackoutTracker Firebase layout

The BT HTTP entry points run in Portfolio (`portfolio-8227c`, europe-west1).
All six functions use the default Firestore database in Portfolio. Both report
handlers share the same report IDs and rate counters. Provider API keys are
bound from Secret Manager in Portfolio.

| Portfolio function | Shared storage |
|---|---|
| BTGetPowerSchedules | bt_power_cache/powerSnapshot |
| BTGetAirAlerts, getAirAlerts, private BTRefreshAirAlerts | bt_air_alerts_cache/current |
| BTSubmitBugReport, legacy submitBlackoutBugReport | bt_bug_reports and bt_bug_report_limits |

## Realtime and fallback

Portfolio exposes one public regional stream per selection at
`https://portfolio-8227c-default-rtdb.europe-west1.firebasedatabase.app/bt/v2/regions/r<uid>.json`.
The UID is the top-level alert territory. Rules in `firebase/bt-database.rules.json`
deny client writes, region enumeration and access to private publisher heads.
Legacy clients can still read verification times from `/bt/v1`. Never publish
personal data, analytics, reports or provider credentials to these paths.

The initial SSE put carries compact regional JSON strings for alerts (a) and
schedules (p, where available). Each topic has its own heartbeat (ah or ph),
UTC milliseconds followed by a dot and the first 24 hex digits of SHA-256 of
the exact UTF-8 string. Publishers use an ETag lease and multi-location PATCH.
Unchanged bodies are omitted. The hash associates a heartbeat with a body,
while HTTPS provides transport authentication. A mismatched pair triggers
a new subscription after one second, at most once per minute.

The desktop filters by location and queue. A different power region uses HTTPS.
On startup it waits about six seconds for SSE before requesting missing data.
Alert decisions expire after 30 seconds. HTTPS fallback starts after 36–39
seconds without renewed verification, with a 15-second polling timer.
Power fallback starts after about seven minutes, with a ten-minute polling timer.
A heartbeat cannot establish all-clear without valid matching data.
Reconnect uses exponential backoff up to one minute plus jitter. Manual
requests remain available. Check billing against actual downloads including
connection overhead, changes, reconnects and legacy HTTP traffic.

Cloud Scheduler jobs in europe-west1 run every minute. `bt-refresh-power` calls
the catalogue GET. The Firestore transaction permits one provider attempt per
five minutes. `bt-refresh-air-alerts` uses OIDC to POST to the private Cloud Run
URL of BTRefreshAirAlerts. Its audience is the service URL without a trailing slash.
The worker waits for the next 30-second freshness boundary within the minute,
honoring leases and backoff. These jobs, including worker wait time, use billed
cloud resources even with no connected clients. Scheduler jitter, provider limits,
cache contention and network delays can delay publication.

## Operations

Use `tools/deploy_bt_function.ps1 -Name BTGetAirAlerts` from PowerShell for a
single named function. It stages alert dependencies via `tools/stage_bt_alerts.ps1`.
The existing legacy submitBlackoutBugReport handler was left in place. For the
private worker retain the service-specific Run Invoker binding for the scheduler.
Avoid project-wide deployments in these shared projects.

Portfolio BT uses `bt-report-compat@portfolio-8227c.iam.gserviceaccount.com`.
This service account has datastore.user scoped to the default Portfolio
database. This includes other collections in that database. It can read
BT_LAPKA_API_KEY and ALERTS_IN_UA_TOKEN in the same project. Only the
corresponding secret is bound to each data function. Its btLivePublisher
role permits Realtime Database instance reads and updates. The report
handlers share the identity. Do not embed credentials in the desktop app.

For rollback use a Portfolio-only revision. Earlier revisions depend on
retired infrastructure. Keep the HTTP handlers available during recovery.
Monitor scheduler job status, age of both heartbeats, HTTP errors and billing.
