const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createService} = require('./service');
test('migrated cache preserves fresh data and avoids a provider request', async () => {
  const data = {schemaVersion: 2, statuses: 'N'.repeat(27), alertsJson: '[]', fetchedAt: 100000};
  const ref = {};
  const db = {doc: path => {assert.equal(path, 'bt_air_alerts_cache/current'); return ref;},
    runTransaction: async fn => fn({get: async r => {assert.equal(r, ref); return {data: () => data};},
      set: () => assert.fail('Fresh cache should not be changed')})};
  const get = createService({db, token: () => assert.fail('No key needed for cache'),
    fetchImpl: () => assert.fail('No provider request'), now: () => 100001});
  const result = await get();
  assert.equal(result.status, 200);
  assert.equal(result.body.stale, false);
  assert.equal(result.body.regions.length, 27);
});
