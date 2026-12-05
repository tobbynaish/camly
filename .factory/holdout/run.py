#!/usr/bin/env python3
"""HOLDOUT SCENARIOS für Camly. Der Builder ist blockiert, das zu lesen.

    .factory/holdout/    <- hier. Protected, ausserhalb des Optimierungs-Loops
    harness/             <- NICHT hier. Der Builder liest alles unter harness/

Alles unter harness/ sitzt im Optimierungs-Loop des Agenten: er kann die Checks
lesen, laufen und iterieren bis sie gruen sind. Diese Assertions unterscheiden
sich nur darin, dass der Builder sie nie sieht.

Szenarien in scenarios.test.ts, kompositionell, gegen die Hard Invariants aus
MISSION.md. Emittiert `HOLDOUT_PASSED scenarios=N assertions=M`.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SCENARIOS = HERE / "scenarios.test.ts"


def main() -> int:
    if not SCENARIOS.exists():
        print("HOLDOUT_ABSENT: keine Szenario-Datei")
        return 1

    p = subprocess.run(
        ["node", "--test", str(SCENARIOS.relative_to(ROOT))],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=120,
    )
    out = (p.stdout or "") + (p.stderr or "")

    scenarios = int(m.group(1)) if (m := re.search(r"^# pass (\d+)", out, re.M)) else 0
    failed = int(m.group(1)) if (m := re.search(r"^# fail (\d+)", out, re.M)) else 0
    assertions = int(m.group(1)) if (m := re.search(r"HOLDOUT_ASSERTIONS=(\d+)", out)) else 0

    if p.returncode != 0 or failed > 0:
        print(f"HOLDOUT_FAIL scenarios={scenarios} failed={failed}")
        print(out[-2000:])
        return 1

    # Empty is not pass: null gelaufene Szenarien oder null Assertions sind kein Bestehen.
    if scenarios == 0 or assertions == 0:
        print(f"HOLDOUT_FAIL: nichts gelaufen (scenarios={scenarios} assertions={assertions})")
        return 1

    print(f"HOLDOUT_PASSED scenarios={scenarios} assertions={assertions}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
