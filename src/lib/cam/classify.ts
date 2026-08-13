import type { BBox, Entity, Pt } from '../dxf/types';

// Rolle einer Kontur im Frästeil.
export type Role = 'outer' | 'inner' | 'hole' | 'open';

export const ROLE_LABEL: Record<Role, string> = {
  outer: 'Außenschnitt',
  inner: 'Ausschnitt',
  hole: 'Bohrung',
  open: 'offen',
};

export const ROLE_ORDER: Role[] = ['outer', 'inner', 'hole', 'open'];

// Frei stehender Kreis unter diesem Durchmesser gilt als Bohrung, sonst als rundes Teil.
const FREE_HOLE_MAX_DIAMETER = 30; // mm

// Ein Kandidat, der andere Konturen umschließen kann. Nur geschlossene
// Konturen kommen infrage, die Hüllbox hängt vorberechnet dran.
interface Container {
  index: number;
  entity: Entity;
  box: BBox;
}

// Automatische Klassifikation per Verschachtelungstiefe.
// Tiefe gerade = Material (außen), ungerade = Loch (innen). Kreise meist Bohrung.
// Der Vorschlag ist eine Heuristik, der Nutzer korrigiert per Klick.
export function classifyDoc(entities: Entity[]): Role[] {
  // Umschließende Kandidaten einmal vorab sammeln statt pro Kontur erneut zu
  // filtern. Ohne das kostet die Heuristik bei jeder Kontur einen vollen
  // Punkt-in-Polygon-Test gegen alle anderen, was bei großen Zeichnungen den
  // Browser-Tab minutenlang blockiert.
  const containers: Container[] = [];
  entities.forEach((e, i) => {
    if (isClosed(e)) containers.push({ index: i, entity: e, box: entityBBox(e) });
  });
  return entities.map((e, i) => classifyOne(e, i, containers));
}

function classifyOne(e: Entity, i: number, containers: Container[]): Role {
  if (!isClosed(e)) return 'open';
  // Verschachtelungstiefe über mehrere Stützpunkte bestimmen, der kleinste
  // Wert gewinnt. So ist die Heuristik robust gegen Punkte, die zufällig in
  // einer tiefereingeschachtelten Kontur (z.B. Bohrung) liegen.
  const samples = samplePoints(e);
  let depth = Infinity;
  for (const pt of samples) {
    let d = 0;
    for (const c of containers) {
      if (c.index === i) continue;
      // Hüllbox zuerst: wer die nicht trifft, kann den Punkt nicht enthalten.
      // Verwirft die meisten Kandidaten in konstanter Zeit, das Ergebnis
      // bleibt identisch zum reinen Punkt-in-Polygon-Test.
      const b = c.box;
      if (pt.x < b.minX || pt.x > b.maxX || pt.y < b.minY || pt.y > b.maxY) continue;
      if (entityContains(c.entity, pt)) d++;
    }
    if (d < depth) depth = d;
  }
  if (!isFinite(depth)) depth = 0;
  if (e.type === 'circle') {
    if (depth % 2 === 1) return 'hole';
    return e.r * 2 <= FREE_HOLE_MAX_DIAMETER ? 'hole' : 'outer';
  }
  return depth % 2 === 0 ? 'outer' : 'inner';
}

// Stützpunkte für die Verschachtelungsprüfung. Bei Polylinien die ersten
// Eckpunkte, bei Kreisen der Mittelpunkt.
function samplePoints(e: Entity): Pt[] {
  switch (e.type) {
    case 'circle':
    case 'arc':
      return [repPoint(e)];
    case 'line':
      return [repPoint(e)];
    case 'polyline': {
      const pts = e.pts.slice(0, Math.min(4, e.pts.length));
      return pts;
    }
  }
}

export function cycleRole(r: Role): Role {
  return ROLE_ORDER[(ROLE_ORDER.indexOf(r) + 1) % ROLE_ORDER.length];
}

// ---- Geometrie-Helfer (auch vom Hit-Test genutzt) ----

export function isClosed(e: Entity): boolean {
  return e.type === 'circle' || (e.type === 'polyline' && e.closed);
}

export function repPoint(e: Entity): Pt {
  switch (e.type) {
    case 'circle':
    case 'arc':
      return { x: e.c.x, y: e.c.y };
    case 'line':
      return { x: (e.a.x + e.b.x) / 2, y: (e.a.y + e.b.y) / 2 };
    case 'polyline': {
      let sx = 0, sy = 0;
      for (const p of e.pts) { sx += p.x; sy += p.y; }
      return { x: sx / e.pts.length, y: sy / e.pts.length };
    }
  }
}

export function entityContains(outer: Entity, pt: Pt): boolean {
  if (outer.type === 'circle') return dist(pt, outer.c) <= outer.r;
  if (outer.type === 'polyline' && outer.closed) return pointInPolygon(pt, outer.pts);
  return false;
}

// Hüllbox einer Kontur. Bei Bögen konservativ die volle Kreishülle, wie beim
// Einpassen in loadDxf.
export function entityBBox(e: Entity): BBox {
  switch (e.type) {
    case 'circle':
    case 'arc':
      return { minX: e.c.x - e.r, minY: e.c.y - e.r, maxX: e.c.x + e.r, maxY: e.c.y + e.r };
    case 'line':
      return {
        minX: Math.min(e.a.x, e.b.x),
        minY: Math.min(e.a.y, e.b.y),
        maxX: Math.max(e.a.x, e.b.x),
        maxY: Math.max(e.a.y, e.b.y),
      };
    case 'polyline': {
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
      for (const p of e.pts) {
        if (p.x < minX) minX = p.x;
        if (p.y < minY) minY = p.y;
        if (p.x > maxX) maxX = p.x;
        if (p.y > maxY) maxY = p.y;
      }
      return { minX, minY, maxX, maxY };
    }
  }
}

// Grobe Flächenschätzung über die Bounding-Box, reicht fürs Hit-Test-Ranking.
// Der Aufschlag von 1 hält entartete (achsparallele) Konturen unterscheidbar.
export function bboxArea(e: Entity): number {
  const b = entityBBox(e);
  const area = (b.maxX - b.minX) * (b.maxY - b.minY);
  return e.type === 'circle' || e.type === 'arc' ? area : area + 1;
}

function pointInPolygon(pt: Pt, poly: Pt[]): boolean {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i].x, yi = poly[i].y, xj = poly[j].x, yj = poly[j].y;
    const intersect = (yi > pt.y) !== (yj > pt.y) &&
      pt.x < ((xj - xi) * (pt.y - yi)) / (yj - yi) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

function dist(a: Pt, b: Pt): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}
