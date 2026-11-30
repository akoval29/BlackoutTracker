# Bug reports

The desktop form sends JSON over HTTPS to `submitBlackoutBugReport` in project
`portfolio-8227c`, region `europe-west1`. Only the description is required.
Diagnostics are collected only on request and can be removed using the same button.
The form retains its contents on failure and retries an unchanged report with
the same ID and payload. Editing after a failed request creates a new ID.

Reports are stored in the default Firestore database, collection
`blackoutBugReports`, keyed by UUID. Fields include description, optional email,
client creation time, server receipt time, status (`new`), and optional
`diagnostics_json` (JSON string). Storage is not used: reports are capped at
128 KiB, descriptions at 10,000 characters. Read reports in Firebase Console
using project IAM access. Existing Firestore rules deny direct client access
to these collections; deployment does not replace the project's rules.

The public endpoint has no embedded client secret. It accepts only JSON POST,
validates the schema, limits each source IP hash to 10 new reports per hour,
and caps compute at 2 instances. `blackoutBugReportLimits` stores SHA-256 IP
hashes and rolling counters; raw IPs are not stored in report documents.
Cloud provider request logs may include networking metadata. These controls
limit ordinary misuse but are not a comprehensive distributed-abuse defense.
Reports and rate-limit documents currently have no automatic retention policy.

Deploy only this codebase/function (other project functions are unrelated):

```powershell
cd firebase/functions
npm ci --ignore-scripts
npm test
cd ../..
firebase deploy --only functions:blackout-reports:submitBlackoutBugReport --project portfolio-8227c --non-interactive
```

Never deploy project-wide rules or functions from another project as part of
this workflow. No Firebase credentials belong in the desktop distribution.
