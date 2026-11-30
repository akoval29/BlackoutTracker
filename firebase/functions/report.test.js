const {test} = require('node:test');
const assert = require('node:assert/strict');
const {validate, handler, MAX_BYTES} = require('./report');
const valid = {schema_version: 1, report_id: '25cf45e7-a1eb-4bda-9f76-84939cb02828',
  created_at: '2026-12-01T00:00:00Z', description: 'Не працює кнопка', email: null, diagnostics: null};

test('optional fields and invalid payloads', () => {
  assert.ok(validate(valid));
  for (const patch of [{description: ' '}, {description: 'x'.repeat(10001)}, {email: 'bad'},
    {diagnostics: []}, {report_id: '../escape'}, {schema_version: 2}, {created_at: 'bad'},
    {diagnostics: {data: 'x'.repeat(MAX_BYTES)}}]) assert.equal(validate({...valid, ...patch}), null);
});

test('persist, retry, conflict, rate limiting and method validation', async () => {
  const docs = new Map();
  const db = {collection: name => ({doc: id => `${name}/${id}`}),
    runTransaction: async fn => fn({get: async key => ({exists: docs.has(key), data: () => docs.get(key)}),
      set: (key, value) => docs.set(key, value), create: (key, value) => docs.set(key, value)})};
  const submit = handler(db, () => 'SERVER_TIME');
  async function call(body = valid, method = 'POST') {
    const response = {set() {return this;}, status(code) {this.code = code; return this;}, json(data) {this.data = data; return this;}};
    await submit({method, is: () => true, body, ip: '127.0.0.1'}, response);
    return response;
  }
  assert.equal((await call()).code, 201);
  assert.equal(docs.get(`blackoutBugReports/${valid.report_id}`).received_at, 'SERVER_TIME');
  assert.equal((await call()).code, 200);
  assert.equal((await call({...valid, description: 'changed'})).code, 409);
  assert.equal((await call(valid, 'GET')).code, 405);
  assert.equal((await call({...valid, email: 'bad'})).code, 400);
  for (let n = 1; n < 10; n++) assert.equal((await call({...valid, report_id: `45cf45e7-a1eb-4bda-9f76-84939cb0282${n}`})).code, 201);
  assert.equal((await call({...valid, report_id: '35cf45e7-a1eb-4bda-9f76-84939cb02828'})).code, 429);
  assert.equal((await call()).code, 200);
});

test('storage failure is not acknowledged as success', async () => {
  const db = {collection: () => ({doc: () => 'ref'}), runTransaction: async () => {throw {code: 'unavailable'};}};
  const response = {set() {return this;}, status(code) {this.code = code; return this;}, json() {return this;}};
  await handler(db, () => null)({method: 'POST', is: () => true, body: valid}, response);
  assert.equal(response.code, 503);
});
