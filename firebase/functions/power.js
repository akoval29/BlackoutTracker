// Shared country snapshot; one upstream attempt per five minutes across instances.
const TTL = 300000;
function compact(data) {
  if (!Array.isArray(data.regions) || data.regions.length !== 22 || !data.syncedAt) throw Error('Invalid snapshot');
  if (!Number.isFinite(Date.parse(data.syncedAt)) || new Set(data.regions.map(r => r.appSlug)).size !== 22)
    throw Error('Invalid snapshot identity');
  const states = new Set(['on', 'off', 'first-half-off', 'second-half-off']);
  for (const r of data.regions) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(r.todayDateIso) || !Array.isArray(r.operators) || !r.operators.length)
      throw Error('Invalid region');
    for (const o of r.operators) {
      if (typeof o.hasEmergency !== 'boolean' || !Array.isArray(o.queues) || !o.queues.length)
        throw Error('Invalid operator');
      for (const q of o.queues) {
        if (typeof q.id !== 'string' || !q.id) throw Error('Invalid queue');
        for (const slots of [q.todaySlots, q.tomorrowSlots]) {
          if (slots !== null && (!Array.isArray(slots) || slots.length !== 24 || slots.some(s => !states.has(s))))
            throw Error('Invalid slots');
        }
      }
    }
  }
  return {syncedAt: data.syncedAt, regions: data.regions.map(r => ({
    id: r.appSlug === 'kyiv-oblast' ? 'kyiv-region' : r.appSlug,
    name: r.name, date: r.todayDateIso, defaultOperator: r.defaultOperatorKey,
    operators: r.operators.map(o => ({key: o.key, name: o.name, emergency: o.hasEmergency,
      queues: o.queues.map(q => ({id: q.id, todaySlots: q.todaySlots, tomorrowSlots: q.tomorrowSlots}))}))
  }))};
}
function handler(db, key, request = fetch, now = Date.now, onSnapshot = async () => {}) {
  const ref = db.doc('bt_power_cache/powerSnapshot');
  return async (req, res) => {
    res.set('Cache-Control', 'no-store');
    if (req.method !== 'GET') return res.status(405).json({error: 'GET required'});
    const {region, operator, queue} = req.query;
    if ([region, operator, queue].some(v => v !== undefined && (typeof v !== 'string' || v.length > 150)))
      return res.status(400).json({error: 'Invalid selection'});
    try {
      const time = now();
      let state;
      const claimed = await db.runTransaction(async tx => {
        state = (await tx.get(ref)).data() || {};
        if (time < (state.nextAttempt || 0)) return false;
        tx.set(ref, {nextAttempt: time + TTL}, {merge: true});
        return true;
      });
      if (claimed) {
        try {
          const upstream = await request('https://api.lapka.help/v1/schedules/full', {
            headers: {Authorization: `Bearer ${key()}`, Accept: 'application/json'},
            signal: AbortSignal.timeout(20000)
          });
          if (!upstream.ok) throw Error('Upstream unavailable');
          const payload = JSON.stringify(compact(await upstream.json()));
          state = {payload, fetchedAt: now()};
          await ref.set(state, {merge: true});
        } catch (_) { /* Keep last good data and the attempt backoff. Never log credentials. */ }
      }
      if (!state.payload) return res.status(503).json({error: 'Snapshot unavailable; retry shortly'});
      const data = JSON.parse(state.payload);
      const meta = {fetchedAt: new Date(state.fetchedAt).toISOString(), syncedAt: data.syncedAt,
        stale: now() - state.fetchedAt > 900000};
      if (!meta.stale) await onSnapshot(state.fetchedAt, data);
      if (!region) return res.json({...meta, regions: data.regions.map(r => ({
        id: r.id, name: r.name, defaultOperator: r.defaultOperator,
        operators: r.operators.map(o => ({key: o.key, name: o.name, queues: o.queues.map(q => q.id)}))
      }))});
      const r = data.regions.find(r => r.id === region);
      const o = r?.operators.find(o => o.key === (operator || r.defaultOperator));
      const q = o?.queues.find(q => q.id === queue);
      if (!r || !o || !q) return res.status(404).json({error: 'Unknown region, operator or queue'});
      return res.json({...meta, region: r.id, date: r.date, operator: o.key, emergency: o.emergency, queue: q});
    } catch (_) { return res.status(503).json({error: 'Schedule temporarily unavailable'}); }
  };
}
const rootIds = {kyiv:'31', 'kyiv-region':'14', vinnytsia:'4', lutsk:'8', dnipro:'9', zhytomyr:'10',
  uzhhorod:'11', zaporizhzhia:'12', 'ivano-frankivsk':'13', kropyvnytskyi:'15', lviv:'27', mykolaiv:'17',
  odesa:'18', poltava:'19', rivne:'5', sumy:'20', ternopil:'21', kharkiv:'22', khmelnytskyi:'3',
  cherkasy:'24', chernivtsi:'26', chernihiv:'25'};
function powerRegions(data) {
  const states = ['on', 'off', 'first-half-off', 'second-half-off'];
  const pack = slots => slots === null ? null : slots.map(s => states.indexOf(s)).join('');
  return data.regions.map(r => [rootIds[r.id], [r.id, r.date, data.syncedAt,
    r.operators.map(o => [o.key, o.emergency, o.queues.map(q =>
      [q.id, pack(q.todaySlots), pack(q.tomorrowSlots)])])]]);
}
module.exports = {handler, compact, powerRegions};
