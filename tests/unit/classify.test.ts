import { test } from 'node:test';
import assert from 'node:assert/strict';
import { classifyDoc, isClosed, cycleRole, entityContains } from '../../src/lib/cam/classify.ts';
import type { Entity } from '../../src/lib/dxf/types.ts';

const rect = (x0: number, y0: number, x1: number, y1: number): Entity =>
  ({ type: 'polyline', pts: [{ x: x0, y: y0 }, { x: x1, y: y0 }, { x: x1, y: y1 }, { x: x0, y: y1 }], closed: true });

test('freistehende geschlossene Kontur ist Aussenschnitt', () => {
  assert.deepEqual(classifyDoc([rect(0, 0, 100, 100)]), ['outer']);
});

test('Kontur in Kontur ist Ausschnitt', () => {
  const roles = classifyDoc([rect(0, 0, 200, 150), rect(40, 40, 160, 110)]);
  assert.deepEqual(roles, ['outer', 'inner']);
});

test('Kreis in einer Kontur ist Bohrung', () => {
  const roles = classifyDoc([rect(0, 0, 200, 150), { type: 'circle', c: { x: 100, y: 75 }, r: 5 }]);
  assert.equal(roles[1], 'hole');
});

test('freier Kreis unter 30 mm Durchmesser gilt als Bohrung', () => {
  assert.deepEqual(classifyDoc([{ type: 'circle', c: { x: 0, y: 0 }, r: 10 }]), ['hole']);
});

test('freier Kreis ueber 30 mm Durchmesser gilt als rundes Teil', () => {
  assert.deepEqual(classifyDoc([{ type: 'circle', c: { x: 0, y: 0 }, r: 40 }]), ['outer']);
});

test('offene Polylinie ist offen', () => {
  const open: Entity = { type: 'polyline', pts: [{ x: 0, y: 0 }, { x: 10, y: 0 }], closed: false };
  assert.deepEqual(classifyDoc([open]), ['open']);
  assert.equal(isClosed(open), false);
});

test('cycleRole laeuft im Kreis und kehrt zurueck', () => {
  assert.equal(cycleRole(cycleRole(cycleRole(cycleRole('outer')))), 'outer');
});

test('entityContains trifft nur geschlossene Konturen', () => {
  assert.equal(entityContains(rect(0, 0, 10, 10), { x: 5, y: 5 }), true);
  assert.equal(entityContains(rect(0, 0, 10, 10), { x: 50, y: 5 }), false);
  assert.equal(entityContains({ type: 'line', a: { x: 0, y: 0 }, b: { x: 10, y: 0 } }, { x: 5, y: 0 }), false);
});
