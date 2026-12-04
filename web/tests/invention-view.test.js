import { test } from 'node:test';
import assert from 'node:assert/strict';
import { votesLabel } from '../js/html/invention-view.js';

test('vote label agrees in number', () => {
  assert.equal(votesLabel(0), '0 visiteur admire cette réussite');
  assert.equal(votesLabel(1), '1 visiteur admire cette réussite');
  assert.equal(votesLabel(2), '2 visiteurs admirent cette réussite');
});
