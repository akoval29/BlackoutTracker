const {onRequest} = require('firebase-functions/v2/https');
const {initializeApp, applicationDefault} = require('firebase-admin/app');
const {publisher, announce} = require('./realtime');
const {getFirestore, FieldValue} = require('firebase-admin/firestore');
const {handler} = require('./report');
initializeApp();
const btDb = getFirestore(initializeApp({projectId: 'niderlands-3bd21'}, 'bt-data'));
const btServiceAccount = 'bt-report-compat@portfolio-8227c.iam.gserviceaccount.com';
const publish = publisher(applicationDefault());
const publishRegions = require('./regional').regionalPublisher('p', applicationDefault());
const {defineSecret} = require('firebase-functions/params');
const lapkaKey = defineSecret('BT_LAPKA_API_KEY');
exports.BTGetPowerSchedules = onRequest({region: 'europe-west1', invoker: 'public',
  cors: false, maxInstances: 2, concurrency: 40, memory: '256MiB', timeoutSeconds: 30,
  serviceAccount: btServiceAccount,
  secrets: [lapkaKey]}, require('./power').handler(btDb, () => lapkaKey.value().trim(), fetch, Date.now,
    (stamp, data) => Promise.all([announce(publish, 'power', stamp),
      publishRegions(stamp, () => require('./power').powerRegions(data))])));
exports.BTSubmitBugReport = onRequest({region: 'europe-west1', invoker: 'public',
  cors: false, maxInstances: 2, concurrency: 20, memory: '256MiB', timeoutSeconds: 30,
  serviceAccount: btServiceAccount}, handler(btDb, () => FieldValue.serverTimestamp()));
exports.submitBlackoutBugReport = onRequest({region: 'europe-west1', invoker: 'public',
  cors: false, maxInstances: 2, concurrency: 20, memory: '256MiB', timeoutSeconds: 30,
  serviceAccount: 'bt-report-compat@portfolio-8227c.iam.gserviceaccount.com'},
handler(btDb, () => FieldValue.serverTimestamp()));
