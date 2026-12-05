#!/usr/bin/env python3
"""Die E2E-Rung fuer Camly. Driver: library.

Gibt die Anzahl assertierter Schritte zurueck, oder None wenn die Journey bricht.

Camly hat kein Backend. Der Hauptnutzungspfad ist die CAM-Pipeline: DXF rein,
klassifizierte Zentrumpfade raus. Die faehrt harness/journey.ts headless gegen
src/lib/, genau die Schnittstelle, die MISSION.md als Reachability-Bedingung nennt.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOURNEY = ROOT / "harness" / "journey.ts"


def run_e2e(app) -> int | None:
    """`app` wird beim library-Driver nicht gebraucht."""
    if not JOURNEY.exists():
        print("  E2E_FAIL  journey.ts fehlt")
        return None

    p = subprocess.run(
        ["node", "harness/journey.ts"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=120,
    )
    out = (p.stdout or "") + (p.stderr or "")

    steps = re.findall(r"^STEP (\S+) (ok|fail)(?: :: (.*))?$", out, re.M)
    failures = [(n, d or "") for n, r, d in steps if r == "fail"]

    for name, result, detail in steps:
        print(f"  E2E  {name} {result}{(' :: ' + detail) if detail else ''}")

    if p.returncode != 0 or failures:
        for name, detail in failures:
            print(f"  E2E_FAIL  {name}: {detail}")
        if not steps:
            print(f"  E2E_FAIL  journey lieferte keine Schritte: {out[-500:]}")
        return None

    return len(steps)


if __name__ == "__main__":
    import sys
    result = run_e2e(None)
    if result is not None:
        print(f"E2E_PASSED steps={result}")
        sys.exit(0)
    print("E2E_FAIL")
    sys.exit(1)
