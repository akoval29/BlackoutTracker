const {test} = require('node:test');
const assert = require('node:assert/strict');
const {handler, compact} = require('./power');
const snapshot = {syncedAt: '2026-12-07T00:00:00Z', regions: Array.from({length: 22}, (_, i) => ({
  appSlug: i ? `region-${i}` : 'kyiv-oblast', name: 'Region', todayDateIso: '2026-12-07',
  defaultOperatorKey: 'op', operators: [{key: 'op', name: 'Operator', hasEmergency: false,
    queues: [{id: '1.1', todaySlots: Array(24).fill('on'), tomorrowSlots: null}]}]
}))};
test('country cache is shared, scoped, backed off and stale on failed refresh', async () => {
  let state = {}, clock = 1000000, calls = 0, fail = false;
  const ref = {set: async value => {Object.assign(state, value);}};
  const db = {doc: () => ref, runTransaction: async fn => fn({get: async () => ({data: () => state}),
    set: (_, value) => Object.assign(state, value)})};
  const serve = handler(db, () => 'secret', async (url, options) => {
    calls++; assert.equal(options.headers.Authorization, 'Bearer secret');
    if (fail) throw Error('unavailable');
    return {ok: true, json: async () => snapshot};
  }, () => clock);
  async function call(query = {}) {
    const result = {code: 200, set() {}, status(code) {this.code = code; return this;}, json(body) {this.body = body; return this;}};
    await serve({method: 'GET', query}, result); return result;
  }
  assert.equal((await call()).body.regions.length, 22);
  for (let i = 0; i < 10; i++) {
    const result = await call({region: 'kyiv-region', queue: '1.1'});
    assert.equal(result.body.queue.id, '1.1'); assert.equal(result.body.regions, undefined);
    assert.equal(JSON.stringify(result.body).includes('secret'), false);
  }
  assert.equal(calls, 1);
  assert.equal((await call({region: 'unknown'})).code, 404);
  clock += 1000000; fail = true;
  assert.equal((await call()).body.stale, true);
  await call(); assert.equal(calls, 2);
});
test('invalid snapshots cannot replace the cache', () => {
  assert.throws(() => compact({regions: []}));
});
