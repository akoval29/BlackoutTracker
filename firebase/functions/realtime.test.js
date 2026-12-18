const {test} = require('node:test');
const assert = require('node:assert/strict');
const {publisher, announce} = require('./realtime');
const credentials = {getAccessToken: async () => ({access_token: 'test'})};

test('only numeric revision leaves the cache, duplicate and older events ignored', async () => {
  const calls = [];
  const send = publisher(credentials, async (url, options) => {
    assert.ok(url.endsWith('/bt/v1/power.json'));
    calls.push(options);
    return {ok: true, headers: new Headers({etag: '"one"'}), json: async () => null};
  });
  await send('power', 1234);
  await send('power', 1234);
  await send('power', 1233);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].body, '1234');
  assert.equal(calls[1].headers['If-Match'], '"one"');
  await assert.rejects(send('reports', 1234));
  await assert.rejects(send('power', {token: 'blocked'}));
});

test('a racing writer cannot regress revisions and publisher failure is nonfatal', async () => {
  let read = 0, writes = 0;
  const send = publisher(credentials, async (_, options) => {
    if (options.method === 'PUT') { writes++; return {status: 412}; }
    return {ok: true, headers: new Headers({etag: '"v"'}), json: async () => ++read * 100};
  });
  await send('alerts', 150);
  assert.equal(read, 2);
  assert.equal(writes, 1);
  await announce(async () => { throw Error('offline'); }, 'alerts', 200);
});
