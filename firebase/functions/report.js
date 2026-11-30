const {createHash} = require('node:crypto');
const MAX_BYTES = 128 * 1024;

function validate(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body) || body.schema_version !== 1 ||
      !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(body.report_id)) return null;
  if (typeof body.description !== 'string' || !body.description.trim() || [...body.description].length > 10000) return null;
  if (body.email !== null && (typeof body.email !== 'string' || body.email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(body.email))) return null;
  if (typeof body.created_at !== 'string' || body.created_at.length > 40 || !Number.isFinite(Date.parse(body.created_at))) return null;
  if (body.diagnostics !== null && (!body.diagnostics || typeof body.diagnostics !== 'object' || Array.isArray(body.diagnostics))) return null;
  if (Buffer.byteLength(JSON.stringify(body)) > MAX_BYTES) return null;
  return {schema_version: 1, report_id: body.report_id.toLowerCase(), created_at: body.created_at,
    description: body.description.trim(), email: body.email, diagnostics: body.diagnostics};
}

function digest(value) { return createHash('sha256').update(value).digest('hex'); }

function handler(db, serverTimestamp) {
  return async (req, res) => {
    res.set('Cache-Control', 'no-store');
    if (req.method !== 'POST') return res.set('Allow', 'POST').status(405).json({error: 'method_not_allowed'});
    if (!req.is('application/json')) return res.status(415).json({error: 'json_required'});
    if (req.rawBody?.length > MAX_BYTES) return res.status(413).json({error: 'too_large'});
    const report = validate(req.body);
    if (!report) return res.status(400).json({error: 'invalid_report'});
    // Store diagnostics as JSON text: Firestore cannot represent nested arrays, and
    // arbitrary diagnostic keys must not become searchable indexed fields.
    const fingerprint = digest(JSON.stringify(report));
    const ref = db.collection('blackoutBugReports').doc(report.report_id);
    const rate = db.collection('blackoutBugReportLimits').doc(digest(req.ip || 'unknown'));
    try {
      const result = await db.runTransaction(async tx => {
        const existing = await tx.get(ref);
        if (existing.exists) return existing.data().fingerprint === fingerprint ? 200 : 409;
        const limit = await tx.get(rate);
        const now = Date.now();
        const previous = limit.exists ? limit.data() : {};
        const active = previous.resetAt > now;
        if (active && previous.count >= 10) return 429;
        tx.set(rate, {count: active ? previous.count + 1 : 1, resetAt: active ? previous.resetAt : now + 3600000});
        const {diagnostics, ...fields} = report;
        tx.create(ref, {...fields, product: 'BlackoutTracker', status: 'new', fingerprint,
          received_at: serverTimestamp(), diagnostics_json: diagnostics === null ? null : JSON.stringify(diagnostics)});
        return 201;
      });
      if (result === 429) res.set('Retry-After', '3600');
      return res.status(result).json(result < 300 ? {ok: true, report_id: report.report_id} : {error: result === 409 ? 'report_conflict' : 'rate_limited'});
    } catch (error) {
      console.error('Bug report persistence failed', {code: error.code || 'unknown'});
      return res.status(503).json({error: 'temporarily_unavailable'});
    }
  };
}

module.exports = {validate, handler, MAX_BYTES};
