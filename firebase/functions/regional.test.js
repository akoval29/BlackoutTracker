const {test} = require('node:test');
const assert = require('node:assert/strict');
const {regionalPublisher, updates} = require('./regional');
const {powerRegions} = require('./power');
const {alertRegions} = require('../air-alerts/regional');
const roots = require('../air-alerts/locations.json').locations.filter(row => !row.parent);

test('every power region matches the client catalogue, preserving half hours', () => {
  const regions = require('../../assets/power-regions.json');
  for (const {id, alertUid} of regions) {
    const rows = powerRegions({regions: [{id, operators: [{key:'test', emergency:false,
      queues:[{id:'1.1', todaySlots:['on','off','first-half-off','second-half-off'],tomorrowSlots:null}]}]}]});
    assert.equal(rows[0][0], alertUid);
    assert.deepEqual(rows[0][1][3][0][2][0], ['1.1','0123',null]);
  }
});

test('scope and minimize alert fields, reject incomplete snapshots', () => {
  const body = {available:true,detailsAvailable:true,stale:false,
    regions:roots.map(r => ({name:r.name,status:'N'})),
    alerts:[{location_uid:'721',alert_type:'air_raid',location_oblast_uid:'14',alert_level:'red',
      started_at:'2026-01-01T00:00:00Z',notes:'private',threats:[{threat_type:'drones',source_message:'private'}]}]};
  const rows = new Map(alertRegions(body));
  assert.equal(rows.size, 27);
  assert.equal(rows.get('14')[2].length, 1);
  assert.equal(rows.get('31')[2].length, 0);
  assert.ok(!JSON.stringify([...rows]).includes('private'));
  assert.throws(() => alertRegions({...body,stale:true}));
  assert.throws(() => alertRegions({...body,alerts:[{location_uid:'unknown'}]}));
});

test('heartbeat sends only changed bodies, retains independent digests', () => {
  const rows = [['14',['14','N',[]]],['31',['31','N',[]]]];
  const first = updates('a', 100, rows);
  rows[1][1][1] = 'R';
  const next = updates('a', 200, rows, first['heads/a'].revisions);
  assert.equal(next['regions/r14/a'], undefined);
  assert.equal(next['regions/r14/ah'], '200.' + first['heads/a'].revisions.r14);
  assert.ok(next['regions/r31/a']);
  assert.equal(next['regions/r14/ph'], undefined);
});

test('publish once per version and skip stale or contended writes', async () => {
  let head = null, count = 0;
  const send = regionalPublisher('a', {getAccessToken: async () => ({access_token:'test'})},
    async (url,opts) => {
      if (!opts.method) return {ok:true,headers:new Headers({etag:'"one"'}),json:async()=>head};
      if (opts.method === 'PUT') {
        assert.equal(opts.headers['If-Match'],'"one"');
        return {ok:true};
      }
      count++;
      head = JSON.parse(opts.body)['heads/a'];
      return {ok:true};
    });
  for (const t of [100,100,90,110]) await send(t, () => [['14', ['14','N',[]]]]);
  assert.equal(count, 2);
  head.lock = Date.now()+5000;
  await send(120, () => []);
  assert.equal(count, 2);
});
