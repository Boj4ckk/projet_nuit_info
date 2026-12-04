import { test } from 'node:test';
import assert from 'node:assert/strict';
import { keep, captured } from '../js/errors.js';

test('captured errors are bounded', () => {
  for (let i = 0; i < 60; i++) keep(`e${i}`, 'test');
  assert.equal(captured.length, 50);
  assert.equal(captured.at(-1).message, 'e59');
});
