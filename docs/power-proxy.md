# Power proxy

`BTGetPowerSchedules` (Node 22, europe-west1, project `niderlands-3bd21`)
uses `BT_LAPKA_API_KEY` from Secret Manager. Never package the local secret file.
The function is deployed with:

```powershell
firebase deploy --only functions:blackout-reports:BTGetPowerSchedules --project niderlands-3bd21
```

GET without parameters returns the region/operator/queue catalogue. GET with
`region`, `operator` and `queue` returns one queue, today/tomorrow slots,
emergency state, source `syncedAt`, proxy `fetchedAt` and `stale`.
These are application catalogue IDs; `kyiv-region` maps to upstream `kyiv-oblast`.
All other upstream app slugs are preserved. Queue IDs must be URL-encoded;
some contain spaces and slashes.

The Firestore document `bt_power_cache/powerSnapshot` in project `niderlands-3bd21` contains one compact JSON
snapshot, successful fetch timestamp, and a transactional next-attempt deadline.
One upstream `/v1/schedules/full` call refreshes all 22 regions, at most once
per five minutes (288 attempts/day under continuous demand). Errors also consume
the backoff, retain last good data, and do not expose upstream errors/credentials.
Cold concurrent requests can receive 503 until the initial snapshot is ready.
Data is stale after 15 minutes without successful fetch; dates and slot completeness
are checked separately. `syncedAt` reflects content changes, not operator verification.
The desktop requests every 15 minutes when automatic updates are enabled.

The offline `assets/power-regions.json` contains the verified operator/queue
catalogue and explicit mappings to alert hierarchy roots. Descendants inherit
the root power region; Kyiv city and oblast are separate. Alerts retain all 27
root territories; unsupported power regions have no queues. Operator and queue
are never inferred from a district or hromada. A changed oblast/operator clears
the queue. Migration prioritizes an existing alert location and clears a queue
if the prior power region differs. Cache identities include region/operator/queue.
Future catalogue changes require refreshing the bundled catalogue; the live
catalogue endpoint makes discrepancies detectable.

The older repository adapters remain in `fetch_reserve_schedule` for diagnostics;
they are not automatically mixed with the new operator-aware schedule selection.

Webhook delivery is not configured by this deployment. A future webhook receiver
needs its own signing secret and HMAC validation, deduplication, changed-queue
merging, and periodic full reconciliation. This GET endpoint is not a webhook URL.
