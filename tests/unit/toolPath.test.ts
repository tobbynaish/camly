import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildToolPaths } from '../../src/lib/cam/toolPath.ts';
import type { Entity } from '../../src/lib/dxf/types.ts';

const circle = (r: number): Entity => ({ type: 'circle', c: { x: 0, y: 0 }, r });
const radiusOf = (pts: { x: number; y: number }[]) => Math.hypot(pts[0].x, pts[0].y);

test('Aussenschnitt am Kreis versetzt den Pfad nach aussen', () => {
  const res = buildToolPaths([circle(20)], ['outer'], 6);
  assert.equal(res.conflicts, 0);
  assert.ok(Math.abs(radiusOf(res.paths[0].pts) - 23) < 1e-6, 'Radius 20 + Fraeserradius 3');
});

test('Bohrung versetzt den Pfad nach innen', () => {
  const res = buildToolPaths([circle(20)], ['hole'], 6);
  assert.equal(res.conflicts, 0);
  assert.ok(Math.abs(radiusOf(res.paths[0].pts) - 17) < 1e-6, 'Radius 20 - Fraeserradius 3');
});

test('Fraeser groesser als Bohrung ergibt Konflikt mit Grund', () => {
  const res = buildToolPaths([circle(4)], ['hole'], 12);
  assert.equal(res.conflicts, 1);
  const p = res.paths[0];
  assert.equal(p.conflict, true);
  assert.equal(p.pts.length, 0, 'Konflikt darf keinen Pfad liefern');
  assert.match(String(p.conflictReason), /Bohrung/);
});

test('Ausschnitt kleiner als Fraeserradius ergibt Konflikt', () => {
  const res = buildToolPaths([circle(2)], ['inner'], 10);
  assert.equal(res.conflicts, 1);
  assert.match(String(res.paths[0].conflictReason), /Ausschnittradius/);
});

test('offene Linie bleibt unveraendert und ohne Konflikt', () => {
  const line: Entity = { type: 'line', a: { x: 0, y: 0 }, b: { x: 10, y: 0 } };
  const res = buildToolPaths([line], ['open'], 6);
  assert.equal(res.conflicts, 0);
  assert.deepEqual(res.paths[0].pts, [{ x: 0, y: 0 }, { x: 10, y: 0 }]);
});

test('jede Entity bekommt genau einen Pfad, Index bleibt erhalten', () => {
  const ents = [circle(20), circle(3), { type: 'line', a: { x: 0, y: 0 }, b: { x: 1, y: 1 } } as Entity];
  const res = buildToolPaths(ents, ['outer', 'hole', 'open'], 6);
  assert.equal(res.paths.length, 3);
  assert.deepEqual(res.paths.map((p) => p.index), [0, 1, 2]);
});

test('geschlossene Polylinie aussen vergroessert die Flaeche', () => {
  const sq: Entity = { type: 'polyline', pts: [{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 100 }, { x: 0, y: 100 }], closed: true };
  const res = buildToolPaths([sq], ['outer'], 8);
  assert.equal(res.conflicts, 0);
  const xs = res.paths[0].pts.map((p) => p.x);
  assert.ok(Math.min(...xs) < 0, 'Aussenversatz muss ueber die Originalkante hinausgehen');
  assert.ok(Math.max(...xs) > 100);
});
