# Mission

**Abgeleitet von:** README.md und dem Projektbriefing von Tobias
**Zuletzt abgeglichen:** 2026-08-16

Diese Datei ist die Grenze, gegen die jedes Issue triagiert wird. Ändert sich das Produkt, ändert sich diese Datei im selben Schritt. Sonst baut das Team am alten Scope weiter und nichts warnt dich.

**Protected File. Kein Agent darf sie ändern.**

## Was Camly ist

Ein Browser-Tool, das CNC-Frästeile aus DXF in fräsfertigen GRBL-G-Code übersetzt, mit KI-gestützten Fräsparametern. Gebaut für die Maslow 4, läuft mit jeder GRBL-CNC. Kein Cloud-Dienst, alles im Browser.

```
DXF -> Konturklassifikation -> KI-Parameter -> CAM (Offset, Tabs, Dogbones) -> G-Code -> Export
       (außen/innen/Bohrung)   (Tabelle + KI)
```

## Für wen

Maker und kleine Werkstätten mit einer Maslow 4 oder anderen GRBL-Fräse, die aus einer DXF-Zeichnung fräsen wollen, ohne sich in CAM-Software einzuarbeiten.

## Stack

TypeScript, Vite, Svelte 5, PWA. Einzige Laufzeit-Abhängigkeit im Kern: `dxf-parser`. Kein Backend, keine Datenbank, kein Konto.

## Reachability-Bedingung

Der CAM-Kern in `src/lib/` ist framework-frei und ohne Svelte importierbar. Das ist die Schnittstelle, gegen die die Harness fährt.

- **Driver: `library`** (`src/lib/**`, direkt per `node --test` und per Node-Import erreichbar)
- Neue Domänenlogik gehört nach `src/lib/`, nicht in `App.svelte`. Was nur durch Klicken im Canvas erreichbar ist, ist für die Fabrik nicht validierbar.

## Kernfähigkeiten (in Scope)

- CAM-Kern: Konturklassifikation, Fräser-Zentrumpfad, Offset, Tabs, Dogbones
- DXF-Import: weitere Entity-Typen, robustere Normalisierung
- G-Code-Erzeugung für GRBL und Export
- Fräsparameter-Tabelle und deren Anwendung
- Job-Analyse: Plattenmaß, Passung auf die Maslow-Arbeitsfläche, Schnittlänge
- Canvas-Vorschau und Bedienung der bestehenden Schritte

## Out of Scope

- Jede Form von Backend, Cloud-Dienst oder Konto. Camly bleibt lokal im Browser
- Erhebung, Speicherung oder Übertragung personenbezogener Daten
- Zahlungsflüsse, Lizenzprüfung, Telemetrie
- Postprocessor für andere Steuerungen als GRBL
- 3D-Fräsen, Mehrachsbearbeitung, Adaptive Clearing
- Neue Laufzeit-Abhängigkeiten ohne Freigabe am Gate
- Alles, was nicht unter Kernfähigkeiten steht

## Hard Invariants

1. **Kein Netzwerkzugriff zur Laufzeit.** Camly rechnet im Browser. Ein Feature, das etwas hochlädt, ist per Definition out of scope.
2. **Konflikte werden gemeldet, nie unterdrückt.** Ein Fräser, der zu groß für eine Kontur ist, ergibt einen Konflikt mit Grund. Ein Pfad ohne Konfliktprüfung ist kaputter Code, kein Feature.
3. **Der CAM-Kern bleibt framework-frei.** Kein Svelte-Import unter `src/lib/`. Sinkt die Testbarkeit, ist das ein Fehler, kein Kompromiss.
4. **Der Merge ist Code.** `harness/ci.py` urteilt, der Workflow merged. Kein Modell entscheidet den Merge.

## Unverrückbare Review-Anforderungen

Auch bei grünen Gates schaut ein Mensch drauf. Der QA-Prüfer setzt dafür `touches_review_required_area: true`.

- Jede Änderung an der G-Code-Erzeugung. Falscher G-Code fährt eine echte Maschine in echtes Material
- Jede Änderung an der Konflikt-Erkennung in `toolPath.ts`
- Jede Änderung an `fitsMaslow` und den Arbeitsflächen-Grenzen in `jobInfo.ts`
- Alles, was Netzwerkzugriff oder eine neue Laufzeit-Abhängigkeit einführt

## Erfolgskriterien

- Ein DXF aus `samples/` läuft ohne Handgriff bis zum Zentrumpfad durch, mit korrekten Rollen
- Konflikte werden gemeldet, nie stillschweigend übergangen
- Der CAM-Kern bleibt ohne Svelte testbar
