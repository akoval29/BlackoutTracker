const { createHash } = require('node:crypto');
const { gzipSync } = require('node:zlib');
const catalog = require('./locations.json');
const locations = new Map(catalog.locations.map(row => [row.uid, row]));
function path(uid) {
  const result = [];
  while (locations.has(uid)) {
    result.unshift(uid);
    uid = locations.get(uid).parent;
  }
  return result;
}
function scoped(body, uid) {
  const ancestors = path(uid);
  let complete = true;
  const alerts = body.alerts === null ? null : body.alerts.filter(alert => {
    const own = path(alert.location_uid);
    if (own.length) return ancestors.includes(alert.location_uid) || own.includes(uid);
    const parent = path(alert.location_oblast_uid);
    if (!parent.length) { complete = false; return false; }
    return parent.includes(uid) || ancestors.includes(parent[parent.length - 1]);
  });
  return { ...body, schemaVersion: 3, locationUid: uid,
    detailsAvailable: body.detailsAvailable && complete,
    regions: body.regions.filter(r => r.name === locations.get(ancestors[0]).name), alerts };
}
function sendResult(req, res, result, uid) {
  const body = uid ? scoped(result.body, uid) : result.body;
  res.set('Cache-Control', 'private, no-cache');
  res.set('Vary', 'Accept-Encoding');
  if (result.status === 503) res.set('Retry-After', String(result.retryAfter));
  const { fetchedAt: _fetchedAt, ...content } = body;
  const etag = `W/"${createHash('sha256').update(JSON.stringify(content)).digest('hex')}"`;
  res.set('ETag', etag);
  if (body.fetchedAt) res.set('X-Alerts-Fetched-At', body.fetchedAt);
  res.set('Access-Control-Expose-Headers', 'ETag, X-Alerts-Fetched-At, Retry-After');
  // A 304 is a renewed confirmation only for a complete, fresh snapshot.
  if (result.status === 200 && body.available && body.detailsAvailable && !body.stale
      && req.get('If-None-Match') === etag) return res.status(304).end();
  const data = Buffer.from(JSON.stringify(body));
  res.set('Content-Type', 'application/json; charset=utf-8');
  // gzip only if accepted and actually smaller, including for legacy full responses.
  if (req.acceptsEncodings('gzip') && data.length > 512) {
    const compressed = gzipSync(data);
    if (compressed.length < data.length) {
      res.set('Content-Encoding', 'gzip');
      return res.status(result.status).end(compressed);
    }
  }
  return res.status(result.status).end(data);
}
module.exports = { scoped, sendResult, validUid: uid => typeof uid === 'string' && locations.has(uid) };
