---
name: lernmaterial-erstellen
description: >-
  Erstellt personalisiertes, lehrplangerechtes Lernmaterial (interaktives HTML-Lernmodul,
  druckfaehiges DIN-A4-Arbeitsblatt inkl. PDF, Hilfekarten und Lehrer-Loesungsheft) ueber
  eine mehrstufige Agenten-Pipeline mit Fachrecherche, Didaktik-Architekt, Material-Autor,
  Test-Designer und doppelter Qualitaetspruefung (Pruefer + Schueler-Simulator). Nutze
  diesen Skill immer, wenn der Nutzer Unterrichtsmaterial, Arbeitsblaetter, Selbstlernmodule,
  Quizze oder Lerneinheiten fuer Schueler erstellen moechte.
---

# Skill: Personalisiertes Lernmaterial erstellen

Dieser Skill fuehrt das Multi-Agenten-System in `e:/dev/Lernen` aus, um vollstaendige, qualitaetsgesicherte Lernpakete zu erstellen.

## Schritt 1: Eingabeparameter pruefen & ggf. klären

Pruefe anhand der Anfrage des Nutzers die **6 Pflichtparameter**:
1. `thema` (z. B. *"Fotosynthese"*, *"Satz des Pythagoras"*)
2. `fach` (z. B. *Biologie, Mathematik, Geschichte, Deutsch, Englisch, Physik*)
3. `schuljahr` (Ganzzahl `1` bis `13`)
4. `schultyp` (`"Grundschule"`, `"Haupt-/Mittelschule"`, `"Realschule"`, `"Gymnasium"`, `"Gesamtschule"`, `"Berufsschule"`, `"Foerderschule"`)
5. `lerndauer_minuten` (Ganzzahl, z. B. `20`, `45`, `90`)
6. `ausgabe_modus`:
   - `"interaktiv"` (eigenstaendige Offline-HTML-Lernumgebung mit Sofort-Feedback & Tipp-Buttons)
   - `"druckfaehig"` (DIN-A4-Arbeitsblatt mit Schreibfeldern + Hilfekarten + Lehrer-Loesungsheft als HTML & PDF)
   - `"beides"` (erzeugt beide Auspraegungen konsistent aus demselben didaktischen Kern)

Sowie optionale Feinsteuerungs-Parameter (werden automatisch sinnvoll vorbelegt, falls nicht genannt):
- `kontext` (Lebensweltbezug / Aufhaenger, z. B. *Fussball, Gaming, Backen, Umwelt*)
- `bundesland` (Default: `"Allgemein (DACH)"`)
- `vorwissen` (Default: `"Lehrplanuebliches Vorwissen der vorherigen Klassenstufe"`)
- `differenzierung` (`"dreistufig"` [Default, mit Tipp-Karten & Knobelaufgabe] oder `"standard"`)
- `sprachniveau` (`"regulaer"` [Default] oder `"sprachsensibel_daz"`)
- `einsatzszenario` (`"selbstlernen"`, `"unterricht_einzelarbeit"`, `"partner_gruppenarbeit"`, `"pruefungsvorbereitung"`)

> **Wichtig:** Fehlen zentrale Pflichtangaben (insbesondere `schuljahr`, `schultyp`, `lerndauer_minuten` oder `ausgabe_modus`), frage den Nutzer vor dem Start kurz und strukturiert ueber `ask_question` danach, anstatt blind zu raten.

## Schritt 2: Multi-Agenten-Workflow starten

Starte die Pipeline ueber das `run_workflow`-Tool:

```python
run_workflow(
    ScriptPath="e:/dev/Lernen/workflows/generate_lernmaterial.py",
    Args={
        "thema": "...",
        "fach": "...",
        "schuljahr": 6,
        "schultyp": "Realschule",
        "lerndauer_minuten": 45,
        "ausgabe_modus": "beides",
        "kontext": "...",
    },
    Description="Lernmaterial-Pipeline: <Thema> (Kl. <X> <Schultyp>, <Modus>)",
)
```

Warte nach dem Aufruf auf die Fertigstellungsmeldung des Workflows (kein aktives Polling noetig).

## Schritt 3: PDF-Export im Druckmodus sicherstellen

Wenn `ausgabe_modus` auf `"druckfaehig"` oder `"beides"` steht, pruefe im `Output:` des Workflows, ob die `.pdf`-Dateien (`druck_arbeitsblatt_schueler.pdf`, `druck_lehrer_loesungsheft.pdf`) bereits erzeugt wurden.
- Falls Microsoft Edge Headless innerhalb der Workflow-Sandbox keine `.pdf`-Dateien schreiben konnte, fuehre **nur den einzelnen PDF-Konvertierungsschritt** ueber `run_command` aus:
  1. Zuerst im Standard-Sandbox-Modus testen: `python e:/dev/Lernen/renderer/pdf_export.py "<absoluter_paket_ordner>"`
  2. Falls Exit-Code `2` gemeldet wird (Browser-Prozess durch Sandbox blockiert), exakt denselben Befehl einmalig mit `BypassSandbox: true` ausfuehren und anschliessend `python e:/dev/Lernen/renderer/build_package.py "<absoluter_paket_ordner>" --no-pdf` aufrufen, damit `index.html` die neuen PDF-Links aufnimmt.

## Schritt 4: Ergebnis uebersichtlich praesentieren

Fasse das Ergebnis kurz zusammen (Lernziele, Zeitaufteilung, Qualitaetsscore aus Pruefer & Schueler-Simulator) und verlinke alle erzeugten Hauptdateien im Zielordner (`output/.../`) klickbar mit `file:///...`-Links:
- `index.html` (Gesamtuebersicht)
- Bei `interaktiv` / `beides`: `interaktiv_schueler.html` & `interaktiv_lehrer_uebersicht.html`
- Bei `druckfaehig` / `beides`: `druck_arbeitsblatt_schueler.pdf` (bzw. `.html`), `druck_hilfekarten.pdf` und `druck_lehrer_loesungsheft.pdf`
