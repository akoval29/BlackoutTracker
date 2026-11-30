const {onRequest} = require('firebase-functions/v2/https');
const {initializeApp} = require('firebase-admin/app');
const {getFirestore, FieldValue} = require('firebase-admin/firestore');
const {handler} = require('./report');
initializeApp();
exports.submitBlackoutBugReport = onRequest({region: 'europe-west1', invoker: 'public',
  cors: false, maxInstances: 2, concurrency: 20, memory: '256MiB', timeoutSeconds: 30},
handler(getFirestore(), () => FieldValue.serverTimestamp()));
