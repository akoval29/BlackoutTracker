# BlackoutTracker Firebase layout

The BT HTTP entry points run in Portfolio (`portfolio-8227c`, europe-west1).
Older Niderlands URLs remain active. Both generations share the same Firestore
documents in `niderlands-3bd21` to preserve rate limits, leases and report IDs.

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
legacy cache writers and network delays can delay publication.

## Operations

Use `tools/deploy_bt_function.ps1 -Name BTGetAirAlerts` from PowerShell for a
single named function. It stages alert dependencies via `tools/stage_bt_alerts.ps1`.
The existing legacy submitBlackoutBugReport handler was left in place. For the
private worker retain the service-specific Run Invoker binding for the scheduler.
Avoid project-wide deployments in these shared projects.

Portfolio BT uses `bt-report-compat@portfolio-8227c.iam.gserviceaccount.com`.
This shared identity already has datastore.user in Niderlands and now also has
access to BT_LAPKA_API_KEY and ALERTS_IN_UA_TOKEN there. Only the appropriate
provider secret is bound to each data function. The identity has the Portfolio
custom role btLivePublisher (firebasedatabase.instances.get and update), which
allows reading and writing existing database instances. Report handlers share
that identity. No key file is included in the client or source tree.

For rollback, pause both named scheduler jobs, keep the HTTP handlers available
for fallback and retain the Niderlands endpoints. Monitor worker status,
revision age, HTTP failures and billing before removing legacy clients.
