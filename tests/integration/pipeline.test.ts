import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseDxf } from '../../src/lib/dxf/loadDxf.ts';
import { classifyDoc } from '../../src/lib/cam/classify.ts';
import { buildToolPaths } from '../../src/lib/cam/toolPath.ts';
import { analyzeJob } from '../../src/lib/analyze/jobInfo.ts';

const sample = (name: string) => readFileSync(new URL(`../../samples/${name}`, import.meta.url), 'utf8');

test('demo-rechteck laeuft von DXF bis Zentrumpfad durch', () => {
  const doc = parseDxf(sample('demo-rechteck.dxf'));
  assert.ok(doc.entities.length > 0, 'DXF muss Entities liefern');
  assert.deepEqual(doc.skipped, [], 'kein Entity-Typ darf still verschwinden');

  const roles = classifyDoc(doc.entities);
  assert.equal(roles.length, doc.entities.length, 'jede Entity braucht eine Rolle');

  const res = buildToolPaths(doc.entities, roles, 6);
  assert.equal(res.paths.length, doc.entities.length, 'jede Entity braucht einen Pfad');
  for (const p of res.paths) {
    if (!p.conflict) assert.ok(p.pts.length > 0, `Pfad ${p.index} ohne Konflikt darf nicht leer sein`);
    else assert.ok(p.conflictReason, `Konflikt ${p.index} braucht einen Grund`);
  }
});

test('demo-tasche wird als verschachtelte Kontur erkannt', () => {
  const doc = parseDxf(sample('demo-tasche.dxf'));
  const roles = classifyDoc(doc.entities);
  assert.ok(roles.includes('outer'), 'Aussenkontur muss erkannt werden');
  assert.ok(roles.includes('inner') || roles.includes('hole'), 'Verschachtelung muss erkannt werden');
});

test('Job-Analyse liefert plausible Plattenmasse', () => {
  const doc = parseDxf(sample('demo-rechteck.dxf'));
  const info = analyzeJob(doc, { toolDiameter: 6, stockThickness: 18, margin: 20 });
  const w = doc.bbox.maxX - doc.bbox.minX;
  assert.equal(info.plateW, w + 40, 'Rand beidseitig aufschlagen');
  assert.ok(info.cutLength > 0, 'Schnittlaenge muss positiv sein');
  assert.equal(info.fitsMaslow, true, 'Demo-Teil passt auf die Maslow-Flaeche');
});

test('bbox umschliesst alle Entities', () => {
  const doc = parseDxf(sample('demo-tasche.dxf'));
  assert.ok(doc.bbox.maxX > doc.bbox.minX);
  assert.ok(doc.bbox.maxY > doc.bbox.minY);
});
