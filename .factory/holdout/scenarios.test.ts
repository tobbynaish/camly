// HOLDOUT. Der Entwickler sieht diese Datei nie.
// Kompositionelle Szenarien gegen die Hard Invariants aus MISSION.md.
// Regel: hier steht nur, was NUR im Zusammenspiel bricht, nichts Isoliertes.
import { test } from 'node:test';
import { assert } from './counted.ts';
import { readFileSync } from 'node:fs';
import { parseDxf } from '../../src/lib/dxf/loadDxf.ts';
import { classifyDoc, cycleRole } from '../../src/lib/cam/classify.ts';
import { buildToolPaths } from '../../src/lib/cam/toolPath.ts';
import type { Role } from '../../src/lib/cam/classify.ts';

const sample = (n: string) => readFileSync(new URL(`../../samples/${n}`, import.meta.url), 'utf8');
const SAMPLES = ['demo-rechteck.dxf', 'demo-tasche.dxf'];

// HO-1: Determinismus. Zweimal derselbe Input, zweimal dasselbe Ergebnis.
// Bricht, sobald irgendwo Zufall, Zeit oder Iterationsreihenfolge einfliesst.
test('HO-1 zweimal parsen und klassifizieren ergibt identische Rollen', () => {
  for (const s of SAMPLES) {
    const a = classifyDoc(parseDxf(sample(s)).entities);
    const b = classifyDoc(parseDxf(sample(s)).entities);
    assert.deepEqual(a, b, `${s}: Klassifikation ist nicht deterministisch`);
  }
});

// HO-2: Nicht-Mutation. Der Pfadbau darf seine Eingaben nicht anfassen.
// Bricht, sobald jemand in-place optimiert. Ein Unit-Test auf das Ergebnis sieht das nie.
test('HO-2 buildToolPaths mutiert weder Entities noch Rollen', () => {
  const doc = parseDxf(sample('demo-tasche.dxf'));
  const roles = classifyDoc(doc.entities);
  const entsBefore = structuredClone(doc.entities);
  const rolesBefore = structuredClone(roles);
  buildToolPaths(doc.entities, roles, 6);
  assert.deepEqual(doc.entities, entsBefore, 'Entities wurden veraendert');
  assert.deepEqual(roles, rolesBefore, 'Rollen wurden veraendert');
});

// HO-3: Monotonie. Ein groesserer Fraeser kann nie weniger Konflikte erzeugen.
// MISSION Hard Invariant 2: Konflikte werden gemeldet, nie unterdrueckt.
test('HO-3 Konfliktzahl steigt monoton mit dem Fraeser-Durchmesser', () => {
  const doc = parseDxf(sample('demo-rechteck.dxf'));
  const roles = classifyDoc(doc.entities);
  let prev = -1;
  for (const d of [1, 3, 6, 10, 14, 20, 30]) {
    const c = buildToolPaths(doc.entities, roles, d).conflicts;
    assert.ok(c >= prev, `Fraeser ${d} mm meldet ${c} Konflikte, vorher waren es ${prev}`);
    prev = c;
  }
});

// HO-4: Korrektur-Komposition. Klassifikation, Nutzerkorrektur, Neubau.
// Aus einer Bohrung wird ein Aussenschnitt: der Pfad muss groesser werden, nicht kleiner.
test('HO-4 Rollenkorrektur von hole zu outer vergroessert den Pfad', () => {
  const ents = [{ type: 'circle' as const, c: { x: 0, y: 0 }, r: 20 }];
  const before = buildToolPaths(ents, ['hole'], 6).paths[0];
  let role: Role = 'hole';
  for (let i = 0; i < 4 && role !== 'outer'; i++) role = cycleRole(role);
  assert.equal(role, 'outer', 'cycleRole erreicht outer nicht');
  const after = buildToolPaths(ents, [role], 6).paths[0];
  const rBefore = Math.hypot(before.pts[0].x, before.pts[0].y);
  const rAfter = Math.hypot(after.pts[0].x, after.pts[0].y);
  assert.ok(rAfter > rBefore, `Aussenpfad ${rAfter} muss groesser sein als Bohrpfad ${rBefore}`);
});

// HO-5: Konflikt-Invariante ueber alle Rollen und Durchmesser hinweg.
// Ein Konflikt ohne Grund oder ein leerer Pfad ohne Konflikt ist ein stiller Fehler.
test('HO-5 jeder Konflikt hat einen Grund, jeder konfliktfreie Pfad hat Punkte', () => {
  // Ueber BEIDE Samples und einen Durchmesserbereich, der die kleinen Bohrungen
  // aus demo-rechteck sicher in den Konfliktbereich zieht. Nur ein Sample zu
  // pruefen liess eine entfernte Konfliktbedingung unbemerkt durch.
  const allRoles: Role[] = ['outer', 'inner', 'hole', 'open'];
  let checked = 0;
  for (const s of SAMPLES) {
    const doc = parseDxf(sample(s));
    const base = classifyDoc(doc.entities);
    for (const d of [3, 8, 16, 24, 40]) {
      for (const forced of allRoles) {
        const roles = base.map(() => forced);
        for (const p of buildToolPaths(doc.entities, roles, d).paths) {
          checked++;
          if (p.conflict) {
            assert.ok(p.conflictReason, `${s}: Konflikt ohne Grund bei Rolle ${forced}, Fraeser ${d}`);
            assert.equal(p.pts.length, 0, `${s}: Konflikt mit Pfad bei Rolle ${forced}, Fraeser ${d}`);
          } else {
            assert.ok(p.pts.length > 0, `${s}: leerer Pfad ohne Konflikt bei Rolle ${forced}, Fraeser ${d}`);
          }
        }
      }
    }
  }
  assert.ok(checked >= 100, `zu wenig geprueft: ${checked}`);
});
