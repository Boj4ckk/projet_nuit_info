import { test } from 'node:test';
import assert from 'node:assert/strict';
import { getRoom, vote, ApiError } from '../js/api.js';

/** @param {number} status @param {any} body */
function stubFetch(status, body) {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return { ok: status < 400, status, json: async () => body };
  };
  return calls;
}

test('GET asks for JSON and encodes the slug', async () => {
  const calls = stubFetch(200, { slug: 'a b' });
  await getRoom('a b');
  assert.equal(calls[0].url, '/api/rooms/a%20b');
  assert.equal(calls[0].init.headers.Accept, 'application/json');
  assert.equal(calls[0].init.method, undefined);
});

test('POST sends a JSON body', async () => {
  const calls = stubFetch(200, { slug: 'x', votes: 3 });
  const res = await vote('x', 'alice');
  assert.equal(calls[0].init.method, 'POST');
  assert.deepEqual(JSON.parse(calls[0].init.body), { alias: 'alice' });
  assert.equal(res.votes, 3);
});

test('contract error envelope becomes an ApiError', async () => {
  stubFetch(404, { error: { code: 'room_not_found', message: 'Salle inconnue' } });
  await assert.rejects(getRoom('nope'), (e) => e instanceof ApiError && e.code === 'room_not_found' && e.status === 404);
});

test('concurrent identical GETs share one request', async () => {
  const calls = stubFetch(200, { slug: 'x' });
  const [a, b] = await Promise.all([getRoom('x'), getRoom('x')]);
  assert.equal(calls.length, 1);
  assert.equal(a, b);
  await getRoom('x');
  assert.equal(calls.length, 2);
});

test('an OK response without a JSON body is an error, not null', async () => {
  globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('empty'); } });
  await assert.rejects(getRoom('y'), (e) => e instanceof ApiError && e.code === 'bad_payload');
});

test('network failure becomes an ApiError', async () => {
  globalThis.fetch = async () => { throw new TypeError('failed'); };
  await assert.rejects(getRoom('x'), (e) => e instanceof ApiError && e.code === 'network');
});
