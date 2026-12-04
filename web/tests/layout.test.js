import { test } from 'node:test';
import assert from 'node:assert/strict';
import { hashToRange, parseRange, yearToX, layoutRoom, segmentAt, SEGMENT_LENGTH } from '../js/scene/layout.js';

const periods = [
  { id: 'a', range: '2006-2015' },
  { id: 'b', range: '2016-2025' },
];

test('hashToRange is deterministic and bounded', () => {
  const v = hashToRange('crispr-cas9', -2, 2);
  assert.equal(v, hashToRange('crispr-cas9', -2, 2));
  assert.ok(v >= -2 && v < 2);
  assert.notEqual(v, hashToRange('other', -2, 2));
});

test('parseRange', () => {
  assert.deepEqual(parseRange('2006-2015'), { start: 2006, end: 2015 });
});

test('yearToX stays inside its segment and grows with time', () => {
  const first = yearToX(2006, '2006-2015', 1);
  const last = yearToX(2015, '2006-2015', 1);
  assert.ok(first > SEGMENT_LENGTH && last < 2 * SEGMENT_LENGTH);
  assert.ok(last > first);
  assert.equal(yearToX(1990, '2006-2015', 0), yearToX(2006, '2006-2015', 0));
});

test('layoutRoom alternates sides and separates same-year pieces', () => {
  const timeline = [
    { period: 'a', inventions: [{ slug: 'x', name: 'X', year: 2010 }, { slug: 'y', name: 'Y', year: 2010 }, { slug: 'z', name: 'Z', year: 2010 }] },
    { period: 'b', inventions: [{ slug: 'w', name: 'W', year: 2020 }] },
  ];
  const items = layoutRoom(timeline, periods);
  assert.deepEqual(items.map((i) => Math.sign(i.z)), [-1, 1, -1, -1]);
  assert.ok(items[2].x - items[0].x >= 1.8);
  assert.equal(items[3].segment, 1);
  assert.ok(items[3].x > SEGMENT_LENGTH);
});

test('segmentAt clamps to existing segments', () => {
  assert.equal(segmentAt(-5, 4), 0);
  assert.equal(segmentAt(SEGMENT_LENGTH + 1, 4), 1);
  assert.equal(segmentAt(999, 4), 3);
});
