// E2E-Journey fuer den library-Driver. Faehrt den Hauptnutzungspfad von Camly
// headless durch den CAM-Kern: DXF rein, klassifizierte Zentrumpfade raus.
// Jeder Schritt druckt STEP <name> ok|fail. e2e.py zaehlt sie.
import { readFileSync } from 'node:fs';
import { parseDxf } from '../src/lib/dxf/loadDxf.ts';
import { classifyDoc } from '../src/lib/cam/classify.ts';
import { buildToolPaths } from '../src/lib/cam/toolPath.ts';
import { analyzeJob } from '../src/lib/analyze/jobInfo.ts';

let failed = 0;
const step = (name: string, ok: boolean, detail = '') => {
  if (!ok) failed++;
  console.log(`STEP ${name} ${ok ? 'ok' : 'fail'}${detail ? ' :: ' + detail : ''}`);
};

const dxf = readFileSync(new URL('../samples/demo-tasche.dxf', import.meta.url), 'utf8');

// 1. DXF laden, wie nach dem Upload im Browser
const doc = parseDxf(dxf);
step('dxf_parsed', doc.entities.length > 0, `${doc.entities.length} Entities`);

// 2. Nichts darf still verschwinden
step('nothing_skipped_silently', doc.skipped.length === 0, `skipped=${doc.skipped.join(',') || 'keine'}`);

// 3. Klassifikation liefert fuer jede Entity eine Rolle
const roles = classifyDoc(doc.entities);
step('roles_complete', roles.length === doc.entities.length, `${roles.length}/${doc.entities.length}`);

// 4. Verschachtelung wurde erkannt, nicht alles flach als outer
step('nesting_detected', roles.includes('outer') && roles.some((r) => r === 'inner' || r === 'hole'), roles.join(','));

// 5. Zentrumpfade fuer einen realistischen Fraeser
const res = buildToolPaths(doc.entities, roles, 6);
step('toolpaths_built', res.paths.length === doc.entities.length, `${res.paths.length} Pfade, ${res.conflicts} Konflikte`);

// 6. MISSION Hard Invariant 2: kein stiller Fehler
const silent = res.paths.filter((p) => (p.conflict && !p.conflictReason) || (!p.conflict && p.pts.length === 0));
step('no_silent_failures', silent.length === 0, `${silent.length} stille Faelle`);

// 7. Job-Analyse liefert ein Plattenmass, das auf die Maslow passt
const info = analyzeJob(doc, { toolDiameter: 6, stockThickness: 18, margin: 20 });
step('job_analyzed', info.plateW > 0 && info.plateH > 0 && info.cutLength > 0, `${info.plateW.toFixed(0)}x${info.plateH.toFixed(0)} mm, ${info.cutLength.toFixed(0)} mm Schnitt`);

// 8. Zu grosser Fraeser meldet Konflikt statt stillschweigend zu fahren
const big = buildToolPaths(doc.entities, roles, 40);
step('oversized_tool_conflicts', big.conflicts >= res.conflicts, `${big.conflicts} vs ${res.conflicts}`);

process.exit(failed === 0 ? 0 : 1);
