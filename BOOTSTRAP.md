# Selbstbootstrap: wie das Agententeam ein neues Repo scharf schaltet

Ziel: Du gibst dem Team Zugriff auf ein Repo, mehr nicht. Es richtet sich selbst ein
und meldet am Ende entweder `BOOTSTRAP_OK` oder eine Liste dessen, was fehlt.
Keine Rueckfragen. Ruecklauf gibt es nur an einer Stelle, und die ist unten benannt.

## Was das Team braucht

| Ding | Wofuer | Wer legt es an |
|---|---|---|
| `GITHUB_TOKEN` als Secret in Paperclip | API-Zugriff des Teams | Mensch, einmalig |
| Schreibrecht auf das Repo | Branches, PRs, Labels | Mensch, einmalig |
| Repo-Admin-Recht | Ruleset und Actions-Einstellungen setzen | Mensch, einmalig |

Der Token braucht Scope `repo` und `workflow`. Ohne `admin`-Recht laeuft das Skript
trotzdem durch, meldet aber, welche Schalter es nicht setzen konnte — und schlaegt
dann fehl, statt so zu tun, als waere es fertig.

## Der Ablauf, den das Team abarbeitet

### 1. Repo lesen, MISSION.md schreiben

Ohne PRD kein Build. Der Architekt liest den Code, schreibt `MISSION.md` und fuellt
**alle** Platzhalter. Der wichtigere Teil ist „Out of Scope", nicht „In Scope".
`factory_doctor.py` blockiert, solange Platzhalter stehen.

Die Sektion **Reachability** ist Pflicht: wie beweist ein Skript, dass die Software
lief? Genau drei Antworten sind zulaessig:

- `http` — es gibt einen Health-Endpunkt, `app_probe.py` pollt ihn
- `cli` — es gibt ein Kommando mit definiertem Exit-Code und Ausgabe
- `library` — es gibt eine Kernfunktion, die importiert und mit echten Daten
  gerufen wird (so laeuft Camly)

Gibt es keine der drei, ist der erste Task der Fabrik, eine zu bauen. Nicht
weitergehen. Ein Gate ohne Reachability ist ein Codegenerator mit Warteschlange.

### 2. Validation Harness bauen

Das ist der Teil, den kein Template abnimmt. Medin ist da eindeutig:
*„The factory harness is templatable. The validation harness is not."*

Die Leiter, in dieser Reihenfolge, jede Stufe mit **positivem Marker und Zahl**:

```
STATIC_OK
UNIT_PASSED tests=N
APP_STARTED driver=<http|cli|library>
E2E_PASSED steps=N
HOLDOUT_PASSED scenarios=N assertions=M
MUTATIONS_TOTAL=N CAUGHT=M
GATE_OK
```

Stillschweigen ist kein Bestanden. Wer keine Zahl meldet, meldet 0, und 0 faellt
gegen den Floor durch.

Die Holdout-Szenarien schreibt der QA-Pruefer, **nicht** der Entwickler, und der
Entwickler sieht sie nicht. Sie pruefen Komposition, nicht Einzelfunktionen:
Determinismus, Nicht-Mutation der Eingabe, Monotonie, Invarianten ueber mehrere
Parameter. Wenn eine Holdout-Assertion nur eine Funktion aufruft, ist sie ein
Unittest am falschen Platz.

### 3. Mutationen: beweisen, dass das Gate rot werden kann

`harness/mutations/run.py` bricht den Code an N definierten Stellen und erwartet,
dass die Suite jedes Mal faellt. `MUTATIONS_CAUGHT` muss `MUTATIONS_TOTAL` sein.

Faengt die Suite eine Mutation nicht, gibt es genau zwei Erklaerungen:
Die Suite ist zu schwach — dann Test nachziehen. Oder die Mutation ist aequivalent,
also verhaltensgleich zum Original — dann Mutationsziel wechseln und im Commit
begruenden, warum sie aequivalent war. Ein aequivalenter Mutant, der als Luecke
verbucht wird, verdirbt die Zahl fuer alle spaeteren Laeufe.

### 4. Floor messen, nicht schaetzen

```bash
python3 harness/ci.py | tee gate.txt      # muss GATE_OK sein
# Zahlen aus gate.txt nach .factory/locks/floor.json uebertragen
```

Der Floor ist die gemessene Untergrenze. Die Ratsche im Workflow prueft
`observed >= floor`. Damit faellt auf, wenn jemand Assertions loescht, um gruen
zu werden. Den Floor **heben** darf nur der Mensch: `.factory/` steht auf der
Protected List, ein PR der Fabrik kommt da nicht ran.

### 5. GitHub scharf schalten

```bash
export GITHUB_TOKEN=...
python3 scripts/factory/bootstrap_github.py apply --repo owner/name
```

Setzt idempotent: 9 Labels, Repo-Schalter (Squash, Auto-Merge, Branch loeschen),
Actions-Rechte (write, **kein** Self-Approve) und das Ruleset `Factory Gate main`:
Default-Branch, PR erforderlich mit 0 Approvals, Required Check `Factory Gate`,
Force-Push und Loeschen gesperrt, Bypass nur fuer Repository-Admin.

Der Bypass ist der Punkt, an dem viele Setups still versagen. Der Mensch steht
drin, damit er im Notfall durchkommt. Der `GITHUB_TOKEN` der Fabrik ist kein
Admin und steht deshalb **nicht** drin — das Gate bindet sie wirklich.

Der Job in `factory-gate.yml` muss `name: Factory Gate` tragen. Der Job-Name ist
der Context des Required Check. Heisst er anders, wartet jeder PR auf einen Check,
den es nicht gibt, und niemand sieht einen Fehler — der PR haengt nur.

### 6. Selbstpruefung statt Selbstbericht

```bash
python3 scripts/factory/bootstrap_github.py verify --repo owner/name
python3 scripts/factory/factory_doctor.py --level 3
```

`verify` liest zurueck, was gesetzt wurde, statt zu behaupten, es gesetzt zu haben.
Erst wenn beide `OK` melden, faehrt das Team den ersten Zyklus.

### 7. Erster Zyklus als Rot-Probe

Der erste PR der Fabrik ist bewusst einer, der **durchfallen muss**: eine Assertion
entfernt oder eine Invariante gebrochen. Zeigt das Gate rot und setzt es
`factory:needs-fix`, ist der Kreis geschlossen. Zeigt es gruen, ist das Gate
Dekoration und alles davor war umsonst.

## Der eine Punkt, an dem das Team fragen muss

Wenn ein PR einen Bereich aus „Unverrueckbare Review-Anforderungen" in `MISSION.md`
beruehrt: Label `factory:needs-human`, Kommentar mit dem Grund, stehen lassen.
Kein Auto-Merge, auch bei gruenem Gate. Das ist die einzige Ausnahme von
„keine Rueckfragen", und sie ist absichtlich eng.

## Level-Leiter

| Level | Automatisch | Mensch |
|---|---|---|
| 1 | Issue → PR | liest Diff, merged |
| 2 | + Validator laeuft, Verdict im PR | merged |
| 3 | + Auto-Merge bei gruenem Gate **und** Label `factory:level3` | schreibt Issues, schneidet Releases |

Level 3 ist erst erreicht, wenn Holdout-Suite, Mutationsbeweis und Floor stehen.
Das Label `factory:level3` ist der Scharfschalter pro PR: ohne es merged der
Workflow nicht, auch wenn alles gruen ist. So bleibt Level 3 eine Entscheidung
und kein Zustand, in den man versehentlich rutscht.
