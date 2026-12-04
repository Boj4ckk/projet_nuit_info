import { test } from 'node:test';
import assert from 'node:assert/strict';
import { plural, verdictTitle, confidenceText, signalLean, formatWeight, formatDate } from '../js/format.js';

test('French plural treats 0 and 1 as singular', () => {
  assert.equal(plural(0, 'salle'), 'salle');
  assert.equal(plural(1, 'salle'), 'salle');
  assert.equal(plural(2, 'salle'), 'salles');
  assert.equal(plural(3, 'admire', 'admirent'), 'admirent');
});

test('verdict titles, uncertain is a stance', () => {
  assert.equal(verdictTitle('human'), 'Humain');
  assert.equal(verdictTitle('machine'), 'Machine');
  assert.equal(verdictTitle('uncertain'), 'Je ne tranche pas');
});

test('confidence in words with thresholds', () => {
  assert.equal(confidenceText(0.56), 'Confiance faible (56 %)');
  assert.equal(confidenceText(0.6), 'Confiance moyenne (60 %)');
  assert.equal(confidenceText(0.92), 'Confiance forte (92 %)');
  assert.equal(confidenceText(0), 'Confiance faible (0 %)');
});

test('signal lean follows the domain sign convention', () => {
  assert.equal(signalLean(0.3), 'human');
  assert.equal(signalLean(-0.9), 'machine');
  assert.equal(signalLean(0), 'neutral');
});

test('weights are signed with French decimals', () => {
  assert.equal(formatWeight(0.3), '+0,30');
  assert.equal(formatWeight(-0.9), '-0,90');
  assert.equal(formatWeight(0), '0,00');
});

test('dates fall back to raw input when invalid', () => {
  assert.equal(formatDate('nope'), 'nope');
  assert.match(formatDate('2026-12-04T01:03:26.997Z'), /2026/);
});
