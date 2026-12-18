const { randomUUID } = require('node:crypto');
const FRESH_MS = 30000;
const LEASE_MS = 45000;
const OBLASTS = [
  'Автономна Республіка Крим', 'Волинська область', 'Вінницька область',
  'Дніпропетровська область', 'Донецька область', 'Житомирська область',
  'Закарпатська область', 'Запорізька область', 'Івано-Франківська область',
  'м. Київ', 'Київська область', 'Кіровоградська область', 'Луганська область',
  'Львівська область', 'Миколаївська область', 'Одеська область',
  'Полтавська область', 'Рівненська область', 'м. Севастополь',
  'Сумська область', 'Тернопільська область', 'Харківська область',
  'Херсонська область', 'Хмельницька область', 'Черкаська область',
  'Чернівецька область', 'Чернігівська область',
];
const valid = value => typeof value === 'string' && /^[RYPN]{27}$/.test(value);

// Persist as JSON to avoid indexing thousands of nested alert/threat fields.
// Bound the payload well below Firestore's 1 MiB document limit.
function normalizeAlerts(payload) {
  if (!payload || !Array.isArray(payload.alerts)) throw new Error('Invalid alerts');
  const text = value => typeof value === 'string' ? value : null;
  const date = value => {
    if (value == null) return null;
    if (typeof value !== 'string' || !Number.isFinite(Date.parse(value))) throw new Error('Invalid date');
    return new Date(value).toISOString();
  };
  const level = value => {
    if (value == null) return null;
    if (!['red', 'yellow'].includes(value)) throw new Error('Invalid level');
    return value;
  };
  const alerts = payload.alerts.map(alert => {
    if (!alert || typeof alert.location_title !== 'string' ||
        !['string', 'number'].includes(typeof alert.location_uid) ||
        typeof alert.location_type !== 'string' || typeof alert.alert_type !== 'string' ||
        !alert.started_at) throw new Error('Invalid alert');
    if (alert.threats != null && !Array.isArray(alert.threats)) throw new Error('Invalid threats');
    return {
      id: typeof alert.id === 'number' || typeof alert.id === 'string' ? alert.id : null,
      location_uid: String(alert.location_uid),
      location_title: alert.location_title,
      location_title_en: text(alert.location_title_en),
      location_type: alert.location_type,
      location_oblast: text(alert.location_oblast),
      location_oblast_uid: alert.location_oblast_uid == null ? null : String(alert.location_oblast_uid),
      location_raion: text(alert.location_raion),
      alert_type: alert.alert_type,
      alert_level: level(alert.alert_level),
      started_at: date(alert.started_at),
      finished_at: date(alert.finished_at),
      updated_at: date(alert.updated_at),
      notes: text(alert.notes),
      threats: (alert.threats || []).map(threat => {
        if (!threat || typeof threat.threat_type !== 'string') throw new Error('Invalid threat');
        return {
          threat_type: threat.threat_type, level: level(threat.level),
          started_at: date(threat.started_at), finished_at: date(threat.finished_at),
          source_message: text(threat.source_message),
        };
      }),
    };
  });
  const json = JSON.stringify(alerts);
  if (Buffer.byteLength(json, 'utf8') > 750000) throw new Error('Alerts exceed cache budget');
  return json;
}

function retryDelay(value, now) {
  if (!value) return 60000;
  const milliseconds = /^\d+$/.test(value) ? Number(value) * 1000 : Date.parse(value) - now;
  return Number.isFinite(milliseconds) ? Math.max(60000, milliseconds) : 60000;
}

function result(data, now) {
  const available = valid(data.statuses) && Number.isFinite(data.fetchedAt);
  let alerts = null;
  try {
    if (data.schemaVersion === 2 && typeof data.alertsJson === 'string') {
      const parsed = JSON.parse(data.alertsJson);
      if (Array.isArray(parsed)) alerts = parsed;
    }
  } catch { /* A corrupt or legacy detail cache must not appear as no active alerts. */ }
  const detailsAvailable = available && alerts !== null;
  return {
    status: available ? 200 : 503,
    retryAfter: Math.max(1, Math.ceil((Math.max(data.nextAttemptAt || 0, data.leaseUntil || 0) - now) / 1000)),
    body: {
      source: 'alerts.in.ua',
      schemaVersion: 2,
      detailsAvailable,
      alerts: detailsAvailable ? alerts : null,
      available,
      stale: !available || !detailsAvailable || now - data.fetchedAt >= FRESH_MS,
      fetchedAt: available ? new Date(data.fetchedAt).toISOString() : null,
      regions: available ? OBLASTS.map((name, index) => ({ name, status: data.statuses[index] })) : [],
    },
  };
}

function createService({ db, token, fetchImpl = fetch, now = Date.now }) {
  const ref = db.doc('bt_air_alerts_cache/current');
  return async function getAlerts() {
    const owner = randomUUID();
    const claim = await db.runTransaction(async transaction => {
      const data = (await transaction.get(ref)).data() || {};
      const time = now();
      if ((data.schemaVersion === 2 && typeof data.alertsJson === 'string' && valid(data.statuses) && time - data.fetchedAt < FRESH_MS) ||
          data.nextAttemptAt > time || data.leaseUntil > time) return { data, acquired: false };
      // Reserve before network I/O. Firestore may retry this callback.
      transaction.set(ref, { leaseOwner: owner, leaseUntil: time + LEASE_MS,
        nextAttemptAt: time + FRESH_MS }, { merge: true });
      return { data, acquired: true };
    });
    if (!claim.acquired) return result(claim.data, now());

    let patch;
    try {
      const key = token();
      if (!key) throw new Error('Missing API token');
      const request = async path => {
        const response = await fetchImpl(`https://api.alerts.in.ua${path}`, {
          headers: { Authorization: `Bearer ${key}` },
          signal: AbortSignal.timeout(8000), redirect: 'error',
        });
        if (!response.ok) {
          const delay = retryDelay(response.headers.get('retry-after'), now());
          const error = new Error('Provider unavailable');
          error.retryMs = Math.max(delay, [401, 403].includes(response.status) ? 300000 : 0);
          throw error;
        }
        return response.json();
      };
      // Sequential: a rate-limit/error response stops this refresh immediately.
      const statuses = await request('/v2/iot/active_air_raid_alerts_by_oblast.json');
      if (!valid(statuses)) throw new Error('Invalid provider response');
      const alertsJson = normalizeAlerts(await request('/v1/alerts/active.json'));
      patch = { schemaVersion: 2, statuses, alertsJson,
        fetchedAt: now(), nextAttemptAt: now() + FRESH_MS };
    } catch (error) {
      // Never log provider errors: they may contain authorization information.
      patch = { nextAttemptAt: now() + (error.retryMs || 60000) };
    }
    const saved = await db.runTransaction(async transaction => {
      const current = (await transaction.get(ref)).data() || {};
      // A late worker must never overwrite the newer owner's result.
      if (current.leaseOwner !== owner) return current;
      const updates = { ...patch, leaseOwner: null, leaseUntil: 0 };
      transaction.set(ref, updates, { merge: true });
      return { ...current, ...updates };
    });
    return result(saved, now());
  };
}
module.exports = { createService, retryDelay, FRESH_MS };
