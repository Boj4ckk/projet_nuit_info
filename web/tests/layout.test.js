import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  hashString, seededRandom, parseRange, yearToZ, layoutGallery, bayAt, bayStartZ, approachPoint, galleryLength, wallSegments, GALLERY,
} from '../js/scene/layout.js';

const periods = [
  { id: 'a', range: '2006-2015' },
  { id: 'b', range: '2016-2025' },
];

test('hash and seeded random are deterministic', () => {
  assert.equal(hashString('crispr'), hashString('crispr'));
  assert.notEqual(hashString('a'), hashString('b'));
  const r1 = seededRandom(42);
  const r2 = seededRandom(42);
  const seq = [r1(), r1(), r1()];
  assert.deepEqual(seq, [r2(), r2(), r2()]);
  assert.ok(seq.every((v) => v >= 0 && v < 1));
});

test('parseRange and gallery length', () => {
  assert.deepEqual(parseRange('2006-2015'), { start: 2006, end: 2015 });
  assert.equal(galleryLength(4), GALLERY.entrance + 4 * GALLERY.bay);
});

test('yearToZ stays inside its bay and moves forward with time', () => {
  const first = yearToZ(2006, '2006-2015', 1);
  const last = yearToZ(2015, '2006-2015', 1);
  assert.ok(first < bayStartZ(1) && last > bayStartZ(2));
  assert.ok(last < first);
  assert.equal(yearToZ(1990, '2006-2015', 0), yearToZ(2006, '2006-2015', 0));
});

test('layoutGallery is deterministic and separates same-wall pieces', () => {
  const timeline = [
    { period: 'a', inventions: ['x', 'y', 'z', 'w'].map((slug) => ({ slug, name: slug, year: 2010 })) },
    { period: 'b', inventions: [{ slug: 'v', name: 'V', year: 2020 }] },
  ];
  const items = layoutGallery(timeline, periods);
  assert.deepEqual(items, layoutGallery(timeline, periods));
  for (const kind of ['left', 'right', 'center']) {
    const zs = items.filter((i) => i.kind === kind).map((i) => i.z);
    zs.slice(1).forEach((z, i) => assert.ok(zs[i] - z >= 2.6 - 1e-9));
  }
  assert.equal(items[4].bay, 1);
  assert.ok(items.every((i) => Math.abs(i.x) <= GALLERY.width / 2));
});

test('bayAt clamps to existing bays', () => {
  assert.equal(bayAt(10, 4), 0);
  assert.equal(bayAt(bayStartZ(1) - 1, 4), 1);
  assert.equal(bayAt(-999, 4), 3);
});

test('wallSegments leaves openings for doors', () => {
  assert.deepEqual(wallSegments(0, 10, []), [{ start: 0, end: 10, lintel: false }]);
  assert.deepEqual(wallSegments(0, 10, [{ at: 7, width: 2 }, { at: 2, width: 2 }]), [
    { start: 0, end: 1, lintel: false },
    { start: 1, end: 3, lintel: true },
    { start: 3, end: 6, lintel: false },
    { start: 6, end: 8, lintel: true },
    { start: 8, end: 10, lintel: false },
  ]);
  assert.deepEqual(wallSegments(0, 2, [{ at: 1, width: 2 }]), [{ start: 0, end: 2, lintel: true }]);
});

test('approachPoint stands in front of the piece', () => {
  const left = approachPoint({ x: -4.4, z: -10, rotationY: Math.PI / 2 }, 2.2);
  assert.ok(Math.abs(left.x - -2.2) < 1e-9 && Math.abs(left.z - -10) < 1e-9);
  const center = approachPoint({ x: 0, z: -10, rotationY: 0 }, 2.2);
  assert.ok(Math.abs(center.z - -7.8) < 1e-9);
});
