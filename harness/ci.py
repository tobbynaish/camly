#!/usr/bin/env python3
"""Der Gate-Entrypoint. `FACTORY_VALIDATE_CMD` zeigt hierhin.

    python harness/ci.py            # der ganze Gate
    python harness/ci.py --quick    # die schnelle Teilmenge die der Entwickler auf sich selbst läuft

THIS FILE IS THE STEP LADDER, AND THE LADDER IS THE SAME IN EVERY FACTORY.

Jedes COMMAND das es läuft steht in harness.config.json, nicht hier. Was NICHT
templatisierbar ist: jede Assertion. Was „funktioniert" für dieses Produkt bedeutet
ist das eine was niemand vorab schreiben kann, und es lebt in e2e.py.

DER CONTRACT, in vier Teilen:

  1. Ein POSITIVER Marker für jede Rung die LIEF. Der Gate grept diese nach Namen.
  2. Ein COUNT wo einer existiert. Ein übersprungener Check und ein bestandener
     Check sind ohne Count nicht unterscheidbar.
  3. Exit NON-ZERO wenn die Software kaputt ist.
  4. Print to STDOUT.
"""
from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
QUICK = "--quick" in sys.argv

CONFIG = json.loads((HERE / "harness.config.json").read_text(encoding="utf-8"))


def resolve(argv: list[str]) -> list[str]:
    """Make argv[0] something the OS can actually execute."""
    if not argv:
        return argv
    head = argv[0]
    if len(head) > 1 and head[0] == head[-1] and head[0] in "\"'":
        head = head[1:-1]
    found = shutil.which(head)
    return [found or head, *argv[1:]]


def run(step: str, cmd: str | list[str], timeout: int = 300) -> tuple[int, str]:
    """One rung. A timeout is a FAILURE, not a skip."""
    argv = resolve(shlex.split(cmd, posix=False) if isinstance(cmd, str) else list(cmd))
    try:
        p = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"TIMEOUT after {timeout}s"
    except OSError as e:
        return 127, f"could not run {argv[0] if argv else cmd!r}: {e}"


def count_from(pattern: str, text: str) -> int | None:
    """Extract a count from command output. Zero is not a pass."""
    if not pattern:
        return None
    m = re.search(pattern, text)
    return int(m.group(1)) if m else None


def main() -> int:
    failures: list[str] = []
    rungs: list[tuple[str, str, int | None]] = []  # (step, marker, count)

    # --- 1. STATIC ---
    static_cmd = CONFIG.get("static", "")
    if static_cmd:
        rc, out = run("static", static_cmd)
        if rc == 0:
            print("STATIC_OK")
            rungs.append(("static", "STATIC_OK", None))
        else:
            failures.append(f"static failed (rc={rc}): {out[-500:]}")
            print(f"STATIC_FAIL: {out[-500:]}")
    else:
        print("STATIC_SKIPPED")

    # --- 2. UNIT ---
    unit_cmd = CONFIG.get("unit", "")
    if unit_cmd:
        rc, out = run("unit", unit_cmd)
        cnt = count_from(CONFIG.get("unit_count_pattern", ""), out)
        if rc == 0 and cnt is not None and cnt > 0:
            print(f"UNIT_PASSED tests={cnt}")
            rungs.append(("unit", "UNIT_PASSED", cnt))
        elif rc == 0 and cnt == 0:
            failures.append("unit: zero tests discovered — not a pass")
            print("UNIT_FAIL: zero tests discovered")
        elif rc == 0:
            print("UNIT_PASSED")
            rungs.append(("unit", "UNIT_PASSED", None))
        else:
            failures.append(f"unit failed (rc={rc}): {out[-500:]}")
            print(f"UNIT_FAIL: {out[-500:]}")
    else:
        print("UNIT_SKIPPED")

    if QUICK:
        # --quick is the subset an implementing node runs on itself.
        # It does NOT include E2E or holdout — those are above the independence line.
        if failures:
            print(f"GATE_FAIL mode=quick failures={len(failures)}")
            return 1
        print("GATE_OK mode=quick")
        return 0

    # --- 3. APP START (driver) ---
    driver = CONFIG.get("driver", "http")
    app_started = False
    if driver == "http":
        http_cfg = CONFIG.get("http", {})
        start_cmd = http_cfg.get("start", "").format(port=8000)
        health_path = http_cfg.get("health_path", "/health")
        health_contains = http_cfg.get("health_contains", "ok")
        boot_timeout = http_cfg.get("boot_timeout_s", 30)
        if start_cmd:
            # Start app in background
            import subprocess as sp
            proc = sp.Popen(resolve(shlex.split(start_cmd, posix=False)),
                          cwd=ROOT, stdout=sp.PIPE, stderr=sp.PIPE)
            import urllib.request, urllib.error, time
            for i in range(boot_timeout):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:8000{health_path}", timeout=2) as r:
                        body = r.read().decode("utf-8", "replace")
                        if health_contains.lower() in body.lower():
                            print(f"APP_STARTED port=8000")
                            app_started = True
                            rungs.append(("app_started", "APP_STARTED", None))
                            break
                except (urllib.error.URLError, ConnectionRefusedError):
                    time.sleep(1)
            if not app_started:
                failures.append("app did not start within boot timeout")
                print("APP_FAIL: did not start")
            # Kill the app
            proc.terminate()
            proc.wait(timeout=10)
    elif driver == "library":
        import_check = CONFIG.get("library", {}).get("import_check", "")
        if import_check:
            rc, out = run("import_check", import_check, timeout=30)
            if rc == 0:
                print("APP_STARTED driver=library")
                app_started = True
                rungs.append(("app_started", "APP_STARTED", None))
            else:
                failures.append(f"import check failed: {out[-500:]}")
                print(f"APP_FAIL: import failed: {out[-500:]}")

    if not app_started and driver != "cli":
        print("E2E_SKIPPED: app not started")
    else:
        # --- 4. E2E ---
        try:
            from e2e import run_e2e
            # For http driver, we need the app running again for E2E
            # In a real factory, appproc.py handles this. Here simplified.
            steps = None
            if driver == "library":
                steps = run_e2e(None)
            if steps is not None and steps > 0:
                print(f"E2E_PASSED steps={steps}")
                rungs.append(("e2e", "E2E_PASSED", steps))
            else:
                failures.append("e2e returned no steps or failed")
                print("E2E_FAIL: no steps asserted")
        except ImportError:
            print("E2E_SKIPPED: no e2e.py")
        except Exception as e:
            failures.append(f"e2e crashed: {e}")
            print(f"E2E_FAIL: {e}")

    # --- 5. HOLDOUT (above the independence line) ---
    holdout_path = ROOT / ".factory" / "holdout" / "run.py"
    if holdout_path.exists():
        rc, out = run("holdout", [sys.executable, str(holdout_path)], timeout=120)
        if rc == 0 and "HOLDOUT_PASSED" in out:
            # Extract scenario and assertion counts
            m = re.search(r"HOLDOUT_PASSED scenarios=(\d+) assertions=(\d+)", out)
            if m:
                print(f"HOLDOUT_PASSED scenarios={m.group(1)} assertions={m.group(2)}")
                rungs.append(("holdout", "HOLDOUT_PASSED", int(m.group(2))))
            else:
                print("HOLDOUT_PASSED")
                rungs.append(("holdout", "HOLDOUT_PASSED", None))
        else:
            failures.append(f"holdout failed: {out[-500:]}")
            print(f"HOLDOUT_FAIL: {out[-500:]}")
    else:
        print("HOLDOUT_ABSENT: nothing above the independence line ran")

    # --- 6. MUTATIONS ---
    mutations_path = ROOT / "harness" / "mutations" / "run.py"
    if mutations_path.exists():
        rc, out = run("mutations", [sys.executable, str(mutations_path)], timeout=120)
        if rc == 0 and "MUTATIONS_CAUGHT" in out:
            m_total = re.search(r"MUTATIONS_TOTAL=(\d+)", out)
            m_caught = re.search(r"MUTATIONS_CAUGHT=(\d+)", out)
            total = m_total.group(1) if m_total else "?"
            caught = m_caught.group(1) if m_caught else "?"
            print(f"MUTATIONS_TOTAL={total} CAUGHT={caught}")
            rungs.append(("mutations", "MUTATIONS_CAUGHT", int(caught) if caught.isdigit() else None))
        else:
            failures.append(f"mutations failed: {out[-500:]}")
            print(f"MUTATIONS_FAIL: {out[-500:]}")
    else:
        print("MUTATIONS_ABSENT: this gate has never been shown to fail")

    # --- GATE VERDICT ---
    if failures:
        print(f"GATE_FAIL failures={len(failures)}")
        for f in failures:
            print(f"  - {f}", flush=True)
        return 1

    print("GATE_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())