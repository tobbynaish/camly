#!/usr/bin/env python3
"""
bootstrap_github.py — richtet die GitHub-Seite der Dark Factory ein.

Das Agententeam ruft dieses Skript auf, sobald es Zugriff auf ein Repo bekommt.
Keine Rueckfrage, kein Klicken, idempotent: zweimal laufen lassen aendert nichts.

Was es setzt:
  1. Die 9 factory:*-Labels (Zustandsautomat des Zyklus)
  2. Repo-Schalter: allow_auto_merge, delete_branch_on_merge, squash erlaubt
  3. Actions-Rechte: Workflows duerfen schreiben, aber KEINE PR-Reviews genehmigen
  4. Das Branch-Ruleset "Factory Gate main":
       - Ziel: Default-Branch
       - PR erforderlich, 0 Approvals (auf Level 3 urteilt Code, kein Mensch)
       - Required Status Check: "Factory Gate"
       - Force-Push und Loeschen des Branches gesperrt
       - Bypass: nur Repository-Admin (der Mensch), NICHT der GITHUB_TOKEN der Fabrik

Was es bewusst NICHT tut:
  - Den Workflow committen. Code kommt per git in das Repo, nicht per API.
    Grund: ein Token, das .github/workflows schreiben darf, kann sich das
    eigene Gate umschreiben. Genau das soll die Protected List verhindern.

Aufruf:
    export GITHUB_TOKEN=...              # scopes: repo, admin:repo_hook nicht noetig
    python3 scripts/factory/bootstrap_github.py apply  --repo owner/name
    python3 scripts/factory/bootstrap_github.py verify --repo owner/name

Exit 0 = fertig und geprueft. Exit 1 = etwas fehlt, Details auf stdout.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"

# Der Zustandsautomat des Zyklus. Farbe ist Bedienoberflaeche, der Name ist Vertrag.
LABELS = [
    ("factory:triaging",    "0e8a16", "Issue wird gerade bewertet"),
    ("factory:accepted",    "0e8a16", "Issue ist scharf geschnitten und darf gebaut werden"),
    ("factory:rejected",    "b60205", "Issue faellt aus dem Scope oder ist nicht testbar"),
    ("factory:in-progress", "1d76db", "Ein Agent arbeitet daran"),
    ("factory:needs-review", "fbca04", "PR steht, Validator laeuft"),
    ("factory:approved",    "0e8a16", "Gate gruen, Verdict sauber"),
    ("factory:needs-fix",   "d93f0b", "Gate rot, zurueck an den Entwickler"),
    ("factory:needs-human", "5319e7", "Beruehrt einen Bereich aus den unverrueckbaren Review-Anforderungen"),
    ("factory:level3",      "000000", "Scharfschalter fuer Auto-Merge. Ohne dieses Label merged der Workflow nicht, auch bei gruenem Gate"),
]

RULESET_NAME = "Factory Gate main"
REQUIRED_CHECK = "Factory Gate"
REPOSITORY_ROLE_ADMIN = 5  # GitHub: 1=Org-Admin, 2=maintain, 4=write, 5=admin


# ---------------------------------------------------------------- HTTP


def call(method: str, path: str, token: str, body: dict | None = None,
         allow: tuple[int, ...] = ()) -> tuple[int, object]:
    """Ein REST-Aufruf. Gibt (status, json) zurueck, wirft nur bei Unerwartetem."""
    url = path if path.startswith("http") else API + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "paperclip-dark-factory-bootstrap")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw.strip() else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            parsed = json.loads(raw) if raw.strip() else None
        except json.JSONDecodeError:
            parsed = raw
        if exc.code in allow:
            return exc.code, parsed
        print(f"  HTTP {exc.code} bei {method} {path}: {parsed}")
        return exc.code, parsed


def token_or_die() -> str:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not tok:
        print("GITHUB_TOKEN fehlt. Ohne Token kein Bootstrap.")
        sys.exit(1)
    return tok


# ---------------------------------------------------------------- Bausteine


def ensure_labels(owner: str, repo: str, token: str) -> bool:
    ok = True
    status, existing = call("GET", f"/repos/{owner}/{repo}/labels?per_page=100", token)
    if status != 200:
        return False
    have = {l["name"]: l for l in existing}
    for name, color, desc in LABELS:
        if name in have:
            cur = have[name]
            if cur.get("color") != color or (cur.get("description") or "") != desc:
                st, _ = call("PATCH", f"/repos/{owner}/{repo}/labels/{urllib.parse.quote(name)}",
                             token, {"new_name": name, "color": color, "description": desc})
                print(f"  label aktualisiert: {name}" if st == 200 else f"  label FEHLER: {name}")
                ok &= st == 200
            else:
                print(f"  label vorhanden:   {name}")
        else:
            st, _ = call("POST", f"/repos/{owner}/{repo}/labels", token,
                         {"name": name, "color": color, "description": desc}, allow=(422,))
            print(f"  label angelegt:    {name}" if st == 201 else f"  label FEHLER:      {name}")
            ok &= st in (201, 422)
    return ok


def ensure_repo_settings(owner: str, repo: str, token: str) -> bool:
    """Squash-Merge und Auto-Merge muessen an sein, sonst scheitert der Workflow beim Mergen."""
    st, _ = call("PATCH", f"/repos/{owner}/{repo}", token, {
        "allow_squash_merge": True,
        "allow_auto_merge": True,
        "delete_branch_on_merge": True,
    })
    print("  Repo-Schalter gesetzt (squash, auto-merge, branch loeschen)" if st == 200
          else "  Repo-Schalter FEHLER")
    return st == 200


def ensure_actions_permissions(owner: str, repo: str, token: str) -> bool:
    """
    Workflows duerfen schreiben (Labels, Kommentare, Merge), aber keine Reviews
    genehmigen. Sonst koennte sich die Fabrik ihre eigene Freigabe erteilen.
    """
    st, _ = call("PUT", f"/repos/{owner}/{repo}/actions/permissions/workflow", token, {
        "default_workflow_permissions": "write",
        "can_approve_pull_request_reviews": False,
    }, allow=(403, 404))
    print("  Actions-Rechte gesetzt (write, kein Self-Approve)" if st in (204, 200)
          else f"  Actions-Rechte nicht gesetzt (HTTP {st}) - Token hat kein admin-Recht")
    return st in (204, 200)


def ruleset_payload() -> dict:
    return {
        "name": RULESET_NAME,
        "target": "branch",
        "enforcement": "active",
        # Der Mensch behaelt Direktzugriff. Der GITHUB_TOKEN der Fabrik ist kein
        # Admin und faellt deshalb NICHT unter den Bypass. Das Gate bindet sie.
        "bypass_actors": [{
            "actor_id": REPOSITORY_ROLE_ADMIN,
            "actor_type": "RepositoryRole",
            "bypass_mode": "always",
        }],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {
                "required_approving_review_count": 0,
                "dismiss_stale_reviews_on_push": False,
                "require_code_owner_review": False,
                "require_last_push_approval": False,
                "required_review_thread_resolution": False,
                "automatic_copilot_code_review_enabled": False,
                "allowed_merge_methods": ["squash"],
            }},
            {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": False,
                "do_not_enforce_on_create": False,
                "required_status_checks": [{"context": REQUIRED_CHECK}],
            }},
        ],
    }


def find_ruleset(owner: str, repo: str, token: str) -> dict | None:
    st, items = call("GET", f"/repos/{owner}/{repo}/rulesets", token)
    if st != 200 or not isinstance(items, list):
        return None
    for item in items:
        if item.get("name") == RULESET_NAME:
            st2, full = call("GET", f"/repos/{owner}/{repo}/rulesets/{item['id']}", token)
            return full if st2 == 200 else item
    return None


def ensure_ruleset(owner: str, repo: str, token: str) -> bool:
    existing = find_ruleset(owner, repo, token)
    if existing:
        st, _ = call("PUT", f"/repos/{owner}/{repo}/rulesets/{existing['id']}",
                     token, ruleset_payload())
        print(f"  Ruleset aktualisiert (id {existing['id']})" if st == 200 else "  Ruleset FEHLER")
        return st == 200
    st, created = call("POST", f"/repos/{owner}/{repo}/rulesets", token, ruleset_payload())
    print(f"  Ruleset angelegt (id {created.get('id')})" if st == 201 else "  Ruleset FEHLER")
    return st == 201


# ---------------------------------------------------------------- Verify


def verify(owner: str, repo: str, token: str) -> bool:
    """
    Nicht 'ich habe es gesetzt', sondern 'ich habe es zurueckgelesen'.
    Empty is not pass gilt auch fuer das Bootstrap selbst.
    """
    problems: list[str] = []

    st, labels = call("GET", f"/repos/{owner}/{repo}/labels?per_page=100", token)
    have = {l["name"] for l in labels} if st == 200 and isinstance(labels, list) else set()
    missing = [n for n, _, _ in LABELS if n not in have]
    if missing:
        problems.append(f"Labels fehlen: {', '.join(missing)}")

    rs = find_ruleset(owner, repo, token)
    if not rs:
        problems.append(f"Ruleset '{RULESET_NAME}' existiert nicht")
    else:
        if rs.get("enforcement") != "active":
            problems.append(f"Ruleset steht auf '{rs.get('enforcement')}', nicht auf 'active'")
        refs = ((rs.get("conditions") or {}).get("ref_name") or {}).get("include") or []
        if "~DEFAULT_BRANCH" not in refs and "~ALL" not in refs:
            problems.append(f"Ruleset zielt nicht auf den Default-Branch (include={refs})")
        types = {r.get("type") for r in (rs.get("rules") or [])}
        for needed, label in [("pull_request", "PR erforderlich"),
                              ("required_status_checks", "Required Status Check"),
                              ("non_fast_forward", "Force-Push gesperrt"),
                              ("deletion", "Branch-Loeschen gesperrt")]:
            if needed not in types:
                problems.append(f"Regel fehlt: {label}")
        for rule in rs.get("rules") or []:
            if rule.get("type") == "required_status_checks":
                ctx = [c.get("context") for c in
                       (rule.get("parameters") or {}).get("required_status_checks") or []]
                if REQUIRED_CHECK not in ctx:
                    problems.append(f"Required Check '{REQUIRED_CHECK}' nicht gesetzt (ist: {ctx})")
        # Der wichtigste Punkt: der Bypass darf den Bot nicht einschliessen.
        for actor in rs.get("bypass_actors") or []:
            if actor.get("actor_type") in ("Integration", "OrganizationAdmin"):
                problems.append(f"Bypass zu weit: {actor}")

    st, workflow_perms = call("GET", f"/repos/{owner}/{repo}/actions/permissions/workflow",
                              token, allow=(403, 404))
    if st == 200 and isinstance(workflow_perms, dict):
        if workflow_perms.get("can_approve_pull_request_reviews"):
            problems.append("Actions duerfen PR-Reviews genehmigen. Die Fabrik koennte sich selbst freigeben.")

    st, repo_info = call("GET", f"/repos/{owner}/{repo}", token)
    if st == 200 and isinstance(repo_info, dict) and not repo_info.get("allow_squash_merge"):
        problems.append("Squash-Merge ist aus, der Workflow merged mit --squash")

    if problems:
        print("BOOTSTRAP_UNVOLLSTAENDIG")
        for p in problems:
            print("  -", p)
        return False
    print(f"BOOTSTRAP_OK repo={owner}/{repo} labels={len(LABELS)} ruleset='{RULESET_NAME}' check='{REQUIRED_CHECK}'")
    return True


# ---------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["apply", "verify"])
    ap.add_argument("--repo", required=True, help="owner/name")
    args = ap.parse_args()

    if "/" not in args.repo:
        print("--repo braucht die Form owner/name")
        return 1
    owner, repo = args.repo.split("/", 1)
    token = token_or_die()

    if args.command == "verify":
        return 0 if verify(owner, repo, token) else 1

    print(f"Bootstrap {owner}/{repo}")
    print("Labels:")
    ensure_labels(owner, repo, token)
    print("Repo:")
    ensure_repo_settings(owner, repo, token)
    ensure_actions_permissions(owner, repo, token)
    print("Ruleset:")
    ensure_ruleset(owner, repo, token)
    print("Pruefung:")
    return 0 if verify(owner, repo, token) else 1


if __name__ == "__main__":
    sys.exit(main())
