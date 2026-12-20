# Workspace-Regeln: Multi-Agenten-System fuer Lernmaterialien (`e:/dev/Lernen`)

Dieses Projekt erzeugt lehrplangerechte, altersangepasste und qualitaetsgesicherte Lernmaterialien fuer Schuelerinnen und Schueler.

## 1. Didaktische Grundprinzipien
- **Constructive Alignment:** Jede Aufgabe im Test-/Uebungsteil muss einem konkreten Lernziel (`LZ1`..`LZn`) zugeordnet sein, und jedes Lernziel muss im Lerntext vollstaendig erarbeitet werden. Es darf nichts abgefragt werden, was im Lerntext nicht erklaert wurde (ausser explizit deklariertem `vorwissen`).
- **Anforderungsbereiche (AFB I-III):**
  - `AFB_I` (Reproduktion): Wissen wiedergeben, benennen, beschreiben (~35-40 % der Punkte).
  - `AFB_II` (Reorganisation & Transfer): Wissen anwenden, vergleichen, erklaeren, einordnen (~40-45 % der Punkte).
  - `AFB_III` (Reflexion & Problemloesung): Begruenden, beurteilen, eigene Loesungswege entwickeln (~15-25 % der Punkte, inklusive Knobel-/Zusatzaufgabe).
- **Didaktische Reduktion:** Weniger ist mehr. Komplexitaet wird altersgerecht reduziert, ohne fachlich falsch zu werden. Begriffe auf der Verbotsliste (`bewusst_weggelassen`) duerfen weder im Lerntext noch in Pflichtaufgaben auftauchen.

## 2. Verbindliche Richtwerte fuer das Zeitbudget (`lerndauer_minuten`)
Sprachmodelle ueberschaetzen systematisch, wie schnell Kinder und Jugendliche lesen und schreiben. Fuer den Didaktik-Architekten gelten folgende Netto-Richtwerte:

| Klassenstufe | Effektive Lesegeschwindigkeit (Sachtext mit Verstehen) | Max. Satzlaenge (Regulaer / DaZ) | Ansprache |
| :--- | :--- | :--- | :--- |
| **Klasse 1-2** | 35-55 Woerter / Min. | 8 / 6 Woerter | `Du` |
| **Klasse 3-4** | 65-95 Woerter / Min. | 12 / 9 Woerter | `Du` |
| **Klasse 5-6** | 100-130 Woerter / Min. | 15 / 11 Woerter | `Du` |
| **Klasse 7-8** | 130-160 Woerter / Min. | 18 / 13 Woerter | `Du` |
| **Klasse 9-10** | 160-190 Woerter / Min. | 20 / 15 Woerter | `Du` (Berufsschule: `Sie` optional) |
| **Klasse 11-13** | 190-230 Woerter / Min. | 24 / 17 Woerter | `Sie` oder `Du` konsistent |

- **Zeitaufteilung (Faustformel):**
  - ~10 % Einstieg & Vorwissen aktivieren
  - ~35-40 % Erarbeitung (Lesen + Grafiken + Verstaendnis-Kurzcheck)
  - ~40-45 % Uebung & Lernzielkontrolle
  - ~10 % Zusammenfassung & Selbstreflexion
- **Einfluss von `ausgabe_modus` auf die Zeitrechnung:**
  - Bei `druckfaehig` und `beides` dauert **Handschrift** ca. 12-20 Woerter/Min. (Unter-/Mittelstufe). Deshalb muss das Text- und Freitext-Volumen ca. 20 % knapper kalkuliert werden als bei reinem `interaktiv`-Modus.

## 3. Strikte Modus-Hygiene (`ausgabe_modus`)
- `aufgabenstellung_druck` darf **niemals** digitale Verben enthalten (*klicke, ziehe, klappe auf, waehle im Dropdown*). Nutze stattdessen Druck-Operatoren (*kreuze an, verbinde, ergaenze in den Luecken, nummeriere von 1 bis ..., schreibe auf die Linien*).
- `svg_code` muss immer eine feste `viewBox="0 0 640 260"` (oder aehnliches Seitenverhaeltnis), klare Rahmen (`stroke`), lesbare Schriftgroessen (`>= 13px`) und hohen Hell-Dunkel-Kontrast besitzen, damit ein Schwarz-Weiss-Schulkopierer nichts verschluckt.

## 4. Einstieg fuer Generierungen
Nutze den Workspace-Skill `.agents/skills/lernmaterial-erstellen/SKILL.md` bzw. das Orchestrierungsskript `workflows/generate_lernmaterial.py` mit anschliessendem Export ueber `renderer/build_package.py`.
