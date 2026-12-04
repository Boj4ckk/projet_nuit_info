import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';

const mem = new Map();
globalThis.localStorage = {
  getItem: (k) => mem.get(k) ?? null,
  setItem: (k, v) => mem.set(k, String(v)),
};
let reduced = false;
globalThis.matchMedia = () => ({ matches: reduced });
globalThis.document = { createElement: () => ({ getContext: () => ({}) }) };
const { hasVoted, markVoted, neighbours, visitorAlias, periodById, sceneEnabled, setSceneEnabled } = await import('../js/store.js');

test('3D is the default with WebGL, reduced motion falls back to DOM, choice wins', () => {
  reduced = false;
  assert.equal(sceneEnabled(), true);
  reduced = true;
  assert.equal(sceneEnabled(), false);
  setSceneEnabled(true);
  assert.equal(sceneEnabled(), true);
  setSceneEnabled(false);
  reduced = false;
  assert.equal(sceneEnabled(), false);
});

beforeEach(() => mem.clear());

test('votes are remembered per slug', () => {
  assert.equal(hasVoted('a'), false);
  markVoted('a');
  markVoted('a');
  assert.equal(hasVoted('a'), true);
  assert.deepEqual(JSON.parse(mem.get('musee.voted')), ['a']);
});

test('alias is stable across calls', () => {
  const a = visitorAlias();
  assert.match(a, /^visiteur-[0-9a-f]{8}$/);
  assert.equal(visitorAlias(), a);
});

test('neighbours at edges and middle', () => {
  const list = [1, 2, 3];
  assert.deepEqual(neighbours(list, (x) => x === 1), { prev: undefined, next: 2 });
  assert.deepEqual(neighbours(list, (x) => x === 2), { prev: 1, next: 3 });
  assert.deepEqual(neighbours(list, (x) => x === 9), {});
});

test('periodById', () => {
  assert.equal(periodById([{ id: 'a' }], 'a').id, 'a');
  assert.equal(periodById([{ id: 'a' }], 'b'), undefined);
});
