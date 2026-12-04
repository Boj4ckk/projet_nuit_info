import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseRoute, hrefFor } from '../js/router.js';

test('static routes', () => {
  assert.deepEqual(parseRoute(''), { view: 'museum' });
  assert.deepEqual(parseRoute('#/'), { view: 'museum' });
  assert.deepEqual(parseRoute('#/registre'), { view: 'registry' });
  assert.deepEqual(parseRoute('#/verification'), { view: 'guardian' });
});

test('slug routes decode the slug', () => {
  assert.deepEqual(parseRoute('#/salle/sante-vivant'), { view: 'room', slug: 'sante-vivant' });
  assert.deepEqual(parseRoute('#/invention/a%20b'), { view: 'invention', slug: 'a b' });
});

test('unknown or malformed routes', () => {
  assert.equal(parseRoute('#/nope').view, 'not-found');
  assert.equal(parseRoute('#/salle').view, 'not-found');
  assert.equal(parseRoute('#/registre/x').view, 'not-found');
  assert.equal(parseRoute('#/salle/a/b').view, 'not-found');
});

test('hrefFor round-trips through parseRoute', () => {
  assert.deepEqual(parseRoute(hrefFor('invention', 'a b')), { view: 'invention', slug: 'a b' });
  assert.deepEqual(parseRoute(hrefFor('room', 'x')), { view: 'room', slug: 'x' });
});
