// Only monotonically increasing verification times leave the shared cache.
const BASE = 'https://portfolio-8227c-default-rtdb.europe-west1.firebasedatabase.app/bt/v1';

function publisher(credential, request = fetch) {
  const seen = new Map();
  return async (topic, stamp) => {
    if (!['alerts', 'power'].includes(topic) || !Number.isSafeInteger(stamp) || stamp <= 0)
      throw new Error('Invalid BT revision');
    if (stamp <= (seen.get(topic) || 0)) return;
    const url = BASE + '/' + topic + '.json';
    const headers = {Authorization: 'Bearer ' + (await credential.getAccessToken()).access_token};
    const signal = AbortSignal.timeout(3500);
    for (let attempt = 0; attempt < 3; attempt++) {
      const read = await request(url, {headers: {...headers, 'X-Firebase-ETag': 'true'}, signal, redirect: 'error'});
      const etag = read.headers.get('etag');
      if (!read.ok || !etag) throw new Error('Revision read failed: ' + read.status);
      const previous = await read.json();
      if (previous >= stamp) {
        seen.set(topic, previous);
        return;
      }
      const write = await request(url, {method: 'PUT', signal, redirect: 'error',
        headers: {...headers, 'If-Match': etag, 'Content-Type': 'application/json'}, body: JSON.stringify(stamp)});
      if (write.status === 412) continue;
      if (!write.ok) throw new Error('Revision write failed: ' + write.status);
      seen.set(topic, stamp);
      return;
    }
    throw new Error('Concurrent BT revision');
  };
}

// Delivery failure must not turn a valid HTTP response into a service outage.
async function announce(publish, topic, stamp) {
  try { await publish(topic, stamp); }
  catch { console.warn('BT revision unavailable', topic); }
}

module.exports = {publisher, announce};
