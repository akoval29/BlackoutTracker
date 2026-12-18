const { onRequest } = require('firebase-functions/v2/https');
const { defineSecret } = require('firebase-functions/params');
const admin = require('firebase-admin');
const { createService, FRESH_MS } = require('./service');
const { publisher, announce } = require('../functions/realtime');
const { regionalPublisher } = require('../functions/regional');
const { alertRegions } = require('./regional');
const { setTimeout: sleep } = require('node:timers/promises');
const { sendResult, validUid } = require('./response');
if (!admin.apps.length) admin.initializeApp();
const apiToken = defineSecret('ALERTS_IN_UA_TOKEN');
const btApp = admin.initializeApp({projectId: 'niderlands-3bd21'}, 'bt-data');
const fetchAlerts = createService({ db: btApp.firestore(), token: () => apiToken.value().trim() });
const publish = publisher(admin.credential.applicationDefault());
const publishRegions = regionalPublisher('a', admin.credential.applicationDefault());
async function getAlerts() {
  const result = await fetchAlerts();
  if (!result.body.stale && result.body.detailsAvailable) {
    const stamp = Date.parse(result.body.fetchedAt);
    await Promise.all([announce(publish, 'alerts', stamp),
      publishRegions(stamp, () => alertRegions(result.body))]);
  }
  return result;
}

exports.getAirAlerts = onRequest({
  region: 'europe-west1', invoker: 'public', cors: true,
  minInstances: 0, maxInstances: 3, concurrency: 40,
  memory: '256MiB', cpu: 1, timeoutSeconds: 30, secrets: [apiToken],
  serviceAccount: 'bt-report-compat@portfolio-8227c.iam.gserviceaccount.com',
}, async (req, res) => {
  // This is intentionally a public, read-only API, including cross-origin clients.
  res.set('Cache-Control', 'no-store');
  if (req.method !== 'GET') return res.set('Allow', 'GET').status(405).json({ error: 'Method not allowed' });
  const uid = req.query.uid;
  if (uid !== undefined && !validUid(uid)) return res.status(400).json({ error: 'Invalid location UID' });
  try {
    const result = await getAlerts();
    return sendResult(req, res, result, uid);
  } catch {
    return res.set('Retry-After', '15').status(503).json({
      source: 'alerts.in.ua', schemaVersion: 2, detailsAvailable: false, alerts: null, available: false, stale: true, fetchedAt: null, regions: [],
    });
  }
});

// Both public names use the same handler and transactional Firestore cache.
exports.BTGetAirAlerts = exports.getAirAlerts;

// Cloud Scheduler runs once per minute. Bridge the sub-minute interval without
// starting a second provider loop or ignoring the shared lease and Retry-After.
exports.BTRefreshAirAlerts = onRequest({
  region: 'europe-west1', invoker: 'private', maxInstances: 1, concurrency: 1,
  memory: '256MiB', cpu: 'gcf_gen1', timeoutSeconds: 85, secrets: [apiToken],
  serviceAccount: 'bt-report-compat@portfolio-8227c.iam.gserviceaccount.com',
}, async (req, res) => {
  if (req.method !== 'POST') return res.sendStatus(405);
  const until = Date.now() + 59000;
  for (let i = 0; i < 5; i++) {
    const result = await getAlerts();
    if (result.body.stale) {
      if (i > 1 || Date.now() + 2000 >= until) break;
      await sleep(2000);
      continue;
    }
    const next = Date.parse(result.body.fetchedAt) + FRESH_MS + 100;
    if (next >= until || i === 4) break;
    await sleep(Math.max(100, next - Date.now()));
  }
  res.status(204).end();
});
