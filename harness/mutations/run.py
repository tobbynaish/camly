#!/usr/bin/env python3
"""MUTATIONS. Beweist, dass der Gate ueberhaupt rot werden kann.

Ein Gate, das nie fehlgeschlagen ist, ist kein Gate, sondern eine Behauptung.
Dieser Runner bricht den Quellcode absichtlich, laeuft die Checks, und verlangt,
dass sie fehlschlagen. Faengt ein Check seine Mutation nicht, ist der Check
Dekoration und der Lauf ist rot.

Jede Mutation wird IMMER zurueckgerollt, auch bei Absturz oder Ctrl-C.

Emittiert MUTATIONS_TOTAL=N CAUGHT=M und MUTATIONS_CAUGHT bei Erfolg.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

# (Name, Datei, Suchtext, Ersatztext, Pruefkommando, warum das gefangen werden muss)
MUTATIONS = [
    (
        # Achtung: `toolDiameter > holeDiameter` ist mathematisch identisch mit
        # `innerR <= 0` und damit ein aequivalenter Mutant, den kein Test fangen
        # kann. Deshalb zielt diese Mutation auf die zweite, wirksame Bedingung.
        "konflikt-erkennung-entfernt",
        "src/lib/cam/toolPath.ts",
        "if (innerR <= 0) {",
        "if (innerR <= -9999) {",
        ["python3", ".factory/holdout/run.py"],
        "MISSION Hard Invariant 2: Konflikte werden gemeldet, nie unterdrueckt",
    ),
    (
        "klassifikation-immer-outer",
        "src/lib/cam/classify.ts",
        "return entities.map((e, i) => classifyOne(e, i, entities));",
        "return entities.map(() => 'outer' as Role);",
        ["python3", "harness/e2e.py"],
        "Der E2E-Pfad muss merken, wenn die Verschachtelung nicht mehr erkannt wird",
    ),
    (
        "pfadbau-mutiert-eingabe",
        "src/lib/cam/toolPath.ts",
        "entities.forEach((e, i) => {",
        "entities.forEach((e, i) => { roles[i] = 'open';",
        ["python3", ".factory/holdout/run.py"],
        "Holdout HO-2: buildToolPaths darf seine Eingaben nicht anfassen",
    ),
]


def check_fails(cmd: list[str]) -> bool:
    """True, wenn das Kommando die Mutation faengt (also fehlschlaegt)."""
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=180)
        return p.returncode != 0
    except subprocess.TimeoutExpired:
        return True  # Timeout zaehlt als gefangen, die Software haengt


def main() -> int:
    total = len(MUTATIONS)
    caught = 0
    escaped: list[str] = []

    for name, rel, find, repl, cmd, why in MUTATIONS:
        path = ROOT / rel
        original = path.read_text(encoding="utf-8")

        if find not in original:
            print(f"  MUTATION_STALE {name}: Anker nicht gefunden in {rel}")
            escaped.append(f"{name} (Anker veraltet)")
            continue

        try:
            path.write_text(original.replace(find, repl, 1), encoding="utf-8")
            if check_fails(cmd):
                caught += 1
                print(f"  MUTATION_CAUGHT {name} :: {why}")
            else:
                escaped.append(f"{name}: {why}")
                print(f"  MUTATION_ESCAPED {name} :: {why}")
        finally:
            path.write_text(original, encoding="utf-8")

    print(f"MUTATIONS_TOTAL={total} MUTATIONS_CAUGHT={caught}")

    if escaped:
        print("MUTATIONS_FAIL: diese Mutationen sind durchgekommen")
        for e in escaped:
            print(f"  - {e}")
        return 1

    print("MUTATIONS_OK alle gefangen")
    return 0


if __name__ == "__main__":
    sys.exit(main())
