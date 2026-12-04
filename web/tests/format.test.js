import { test } from 'node:test';
import assert from 'node:assert/strict';
import { plural } from '../js/format.js';

test('French plural treats 0 and 1 as singular', () => {
  assert.equal(plural(0, 'salle'), 'salle');
  assert.equal(plural(1, 'salle'), 'salle');
  assert.equal(plural(2, 'salle'), 'salles');
  assert.equal(plural(3, 'admire', 'admirent'), 'admirent');
});
