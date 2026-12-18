const {createHash} = require('node:crypto');
const BASE = 'https://portfolio-8227c-default-rtdb.europe-west1.firebasedatabase.app/bt/v2';

function updates(key, stamp, rows, previous) {
  const patch = {};
  const revisions = {};
  for (const [uid, value] of rows) {
    const region = 'r' + uid;
    if (!/^r[0-9]+$/.test(region) || revisions[region]) throw Error('Invalid scope');
    // A JSON string preserves empty lists and nulls in the RTDB tree.
    const content = JSON.stringify(value);
    const rev = createHash('sha256').update(content).digest('hex').slice(0, 24);
    revisions[region] = rev;
    const path = 'regions/' + region + '/';
    if (previous?.[region] !== rev) patch[path + key] = content;
    patch[path + key + 'h'] = stamp + '.' + rev;
  }
  if (!Object.keys(revisions).length) throw Error('No regions');
  patch['heads/' + key] = {stamp, revisions};
  return patch;
}

function regionalPublisher(key, credential, request = fetch) {
  if (!['a', 'p'].includes(key)) throw Error('Bad topic');
  let last = 0, busy = false;
  return async (stamp, encode) => {
    if (busy || !Number.isSafeInteger(stamp) || stamp <= last) return;
    busy = true;
    try {
      const headers = {Authorization: 'Bearer ' + (await credential.getAccessToken()).access_token};
      const options = {signal: AbortSignal.timeout(4500), redirect: 'error'};
      const url = BASE + '/heads/' + key + '.json';
      const res = await request(url, {...options, headers: {...headers, 'X-Firebase-ETag': 'true'}});
      if (!res.ok || !res.headers.get('etag')) throw Error('No head');
      const head = await res.json() || {};
      if (head.stamp >= stamp) { last = head.stamp; return; }
      if (head.lock > Date.now()) return;
      const patch = updates(key, stamp, encode(), head.revisions);
      // Exclude competing HTTP and scheduled writers. The bounded lease also
      // allows retry after a failed write without advancing the published time.
      const claim = await request(url, {...options, method: 'PUT',
        headers: {...headers, 'If-Match': res.headers.get('etag'), 'Content-Type': 'application/json'},
        body: JSON.stringify({...head, lock: Date.now() + 8000})});
      if (claim.status === 412) return;
      if (!claim.ok) throw Error('Lease failed');
      const write = await request(BASE + '.json?print=silent', {...options, method: 'PATCH',
        headers: {...headers, 'Content-Type': 'application/json'}, body: JSON.stringify(patch)});
      if (!write.ok) throw Error('Update failed');
      last = stamp;
    } catch {
      console.warn('BT regional publication failed', key);
    } finally {
      busy = false;
    }
  };
}
module.exports = {regionalPublisher, updates};
