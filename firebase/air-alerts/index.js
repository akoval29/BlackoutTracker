const { onRequest } = require('firebase-functions/v2/https');
const { defineSecret } = require('firebase-functions/params');
const admin = require('firebase-admin');
const { createService } = require('./service');
const { sendResult, validUid } = require('./response');
if (!admin.apps.length) admin.initializeApp();
const apiToken = defineSecret('ALERTS_IN_UA_TOKEN');
const btApp = admin.initializeApp({projectId: 'niderlands-3bd21'}, 'bt-data');
const getAlerts = createService({ db: btApp.firestore(), token: () => apiToken.value() });

exports.getAirAlerts = onRequest({
  region: 'europe-west1', invoker: 'public', cors: true,
  minInstances: 0, maxInstances: 3, concurrency: 40,
  memory: '256MiB', cpu: 1, timeoutSeconds: 30, secrets: [apiToken],
  serviceAccount: 'bt-backend@niderlands-3bd21.iam.gserviceaccount.com',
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
