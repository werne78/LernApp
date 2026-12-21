# LernApp – Lokaler Multi-Agenten-Generator für Lernmaterialien

**LernApp** ist eine portable, abhängigkeitsfreie Web- und CLI-Anwendung (reines Python 3.10+ ohne externe `pip`-Pakete), die über ein lokal laufendes **`llama.cpp` (`llama-server` auf `http://localhost:8080`)** qualitätsgesicherte, altersgerechte Lernmaterialien für Schülerinnen und Schüler erstellt.

## Highlights
* **Zwei Ausgabe-Modi (oder beides gleichzeitig):**
  * **Druckfähig (`druckfaehig`):** DIN-A4-Schüler-Arbeitsblatt (mit Linien-/Karofeldern & Punkten), ausschneidbare **gestufte Hilfekarten (*Scaffolding*)** sowie ein strikt getrenntes **Lehrer-Lösungsheft mit Erwartungshorizont** – als HTML-Druckvorschau und automatisches **PDF** (über lokales Microsoft Edge Headless).
  * **Interaktiv (`interaktiv`):** Eigenständige, 100 % offline-fähige HTML5-Lernumgebung mit Fortschrittsbalken, 6 Aufgabentypen (*Multiple-Choice, Lückentext mit Wortspeicher, Zuordnung, Reihenfolge, Richtig/Falsch, Freitext mit Selbstcheck*), gestuften Tipp-Buttons und Gesamtauswertung.
* **6-Phasen-Multi-Agenten-Pipeline mit doppeltem Quality Gate:**
  1. **Recherche-Agent:** Erstellt Faktenbasis, Fachbegriffe und typische Schüler-Fehlvorstellungen (*Misconceptions*).
  2. **Didaktik-Architekt:** Plant Lernziele (AFB I–III), didaktische Reduktion (`bewusst_weggelassen`) und ein realistisches Zeit-/Wortbudget inkl. Handschrift-Faktor.
  3. **Material- & Medien-Autor:** Verfasst Einstieg, Lerntexte, Merksätze, Glossar und drucktaugliche Inline-SVGs/Tabellen.
  4. **Test- & Differenzierungs-Designer:** Erstellt Aufgaben passend zu den Lernzielen, Hilfekarten, Sternchen-/Knobelaufgaben und Musterlösungen.
  5. **Doppeltes Quality Gate:** Fach- & Didaktik-Prüfer + lösungsblinder **Schüler-Simulator** (automatische Korrekturschleife bei Mängeln).
  6. **Deterministischer Renderer & Export:** Erzeugt fertige HTML-Apps, DIN-A4-PDFs und eine Paket-Übersicht (`index.html`).
* **Eingebaute Sicherheits-Härtung:**
  * Optionale Web-Recherche per Default **aus** (100 % offline) oder auf eine kuratierte **Bildungs-Allowlist** (*Wikipedia, Klexikon, Planet Wissen, LEIFIphysik, bpb, Landesbildungsserver*) beschränkt.
  * **SSRF-Schutz** (nur HTTPS, Blockierung privater/lokaler IPs auch nach Redirects), **HTML-Klartext-Extraktion mit Prompt-Injection-Quarantäne**, **SVG-Allowlist-Sanitizer** und strenge **Content-Security-Policy (CSP)**.

---

## Voraussetzungen
* **Windows 10/11** – **kein vorinstalliertes Python erforderlich!** `install.bat` richtet automatisch eine eigene, lokale **Python-3.12-Embeddable-Runtime** unter `runtime/python/` ein (keine externen `pip`-Pakete, 100 % portabel).
* Ein separat laufender **`llama.cpp` Server** (`llama-server`) auf `http://localhost:8080` (URL in den Einstellungen anpassbar). Empfohlen werden lokale Modelle ab 12B–32B Parametern (z. B. *Qwen 2.5/3 14B–32B* oder *Gemma 3 12B–27B*).
* Optional: **Microsoft Edge** (auf Windows vorinstalliert) für den automatischen DIN-A4-PDF-Export.

---

## Schnellstart

1. **`install.bat` ausführen** – lädt einmalig die lokale Python-3.12-Runtime nach `runtime/python/` (~11 MB), legt `config.json` mit `http://localhost:8080/v1` an und führt die automatisierten Selbsttests aus. Danach kann der gesamte Ordner portabel auf jeden Windows-PC kopiert werden.
2. **`start.bat` ausführen** – startet die lokale Web-UI fensterlos im Hintergrund über die lokale Python-Runtime unter `http://127.0.0.1:8766` und öffnet sie automatisch im Browser (Port in `config.json` oder im Tab *Einstellungen* änderbar; Beenden über den **Beenden**-Button in der UI oder `stop.bat`).
3. Im Tab **„1. Neues Lernmaterial“** Thema, Fach, Schuljahr, Schultyp, Lerndauer, Ausgabe-Modus, ggf. Ausschlüsse und Web-Recherche konfigurieren und auf **„Lernmaterial erstellen“** klicken.

### Alternativ per Kommandozeile (CLI)
```bash
run_cli.bat --thema "Fotosynthese" --fach "Biologie" --schuljahr 6 --schultyp "Realschule" --dauer 45 --modus beides
```

### Tests ausführen
```bash
runtime\python\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

---

## Projektstruktur
```text
LernApp/
├── install.bat              # Portabler Windows-Installer (laedt lokales Python 3.12 + Selbsttest)
├── start.bat                # Startet die lokale Web-UI fensterlos auf Port 8766
├── stop.bat                 # Beendet den lokalen Web-UI-Hintergrundserver
├── run_cli.bat              # CLI-Starter mit portabler Python-Runtime
├── cli.py                   # Kommandozeilen-Einstieg
├── runtime/python/          # Lokale portable Python-3.12-Runtime (durch install.bat angelegt)
├── core/                    # llama.cpp-Client, gehaertete Web-Recherche, 6-Phasen-Pipeline
├── webapp/                  # Lokaler HTTP-Server & 100% offline Web-UI
├── prompts/                 # Rollen-Prompts der 6 Spezial-Agenten
├── schemas/                 # JSON-Schemas & deterministischer Validator
├── renderer/                # Interaktiver HTML5-Renderer, DIN-A4-Print, PDF-Export, SVG-Sanitizer
├── tests/                   # Sicherheits-, Pipeline- und Web-UI-Tests
├── workflows/               # Optionaler Antigravity-Workflow-Adapter
└── output/                  # Generierte Lernpakete (lokal)
```
