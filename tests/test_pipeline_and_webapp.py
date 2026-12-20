"""End-to-end integration tests with a local mock llama.cpp server and the Web-UI server."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.config import DEFAULT_CONFIG
from core.llm_client import LlamaCppClient
from core.pipeline import run_pipeline
from webapp.server import create_server


def _sample_payloads() -> dict[str, dict]:
    return {
        "RechercheFaktenbasis": {
            "kernthema_zusammenfassung": "Test-Zusammenfassung zur Bruchrechnung.",
            "gesicherte_fakten": [
                {"id": "F1", "aussage": "Zaehler oben, Nenner unten.", "erklaerung": "Grundaufbau eines Bruchs.", "relevanz": "kernwissen"},
                {"id": "F2", "aussage": "Gleichnamige Brueche haben denselben Nenner.", "erklaerung": "Man addiert nur die Zaehler.", "relevanz": "kernwissen"},
                {"id": "F3", "aussage": "Erweitern aendert den Wert nicht.", "erklaerung": "Zaehler und Nenner mal dieselbe Zahl.", "relevanz": "kernwissen"},
                {"id": "F4", "aussage": "Kuerzen vereinfacht das Ergebnis.", "erklaerung": "Durch gemeinsamen Teiler teilen.", "relevanz": "vertiefung"},
            ],
            "fachbegriffe": [
                {"begriff": "Zaehler", "fachliche_definition": "Oberer Teil des Bruchs.", "schuelergerechte_erklaerung": "Zaehlt die Stuecke."},
                {"begriff": "Nenner", "fachliche_definition": "Unterer Teil des Bruchs.", "schuelergerechte_erklaerung": "Nennt die Gesamtstuecke."},
                {"begriff": "Hauptnenner", "fachliche_definition": "Gemeinsames Vielfaches.", "schuelergerechte_erklaerung": "Passender gemeinsamer Nenner."},
            ],
            "typische_fehlvorstellungen": [
                {"fehlvorstellung": "Nenner plus Nenner rechnen.", "warum_falsch": "Stueckgroesse aendert sich nicht.", "wie_korrigieren": "Pizza-Stuecke zaehlen."},
                {"fehlvorstellung": "Nur den Zaehler erweitern.", "warum_falsch": "Wert veraendert sich.", "wie_korrigieren": "Immer oben und unten multiplizieren."},
            ],
            "kontext_ideen": [
                {"aufhaenger": "Pizza-Party", "bezug_zum_thema": "Stuecke aufteilen", "konkrete_beispielsituation": "1/2 Pizza plus 1/4 Pizza."},
                {"aufhaenger": "Schokoladentafel", "bezug_zum_thema": "Riegel zaehlen", "konkrete_beispielsituation": "Teilen mit Freunden."},
            ],
            "zahlen_daten_beispiele": ["1/2 + 1/4 = 3/4"],
        },
        "DidaktischerBauplan": {
            "titel_der_lerneinheit": "Brueche sicher addieren",
            "untertitel_motivation": "Mit Pizza-Stuecken zum Bruchrechen-Profi",
            "lernziele": [
                {"id": "LZ1", "anforderungsbereich": "AFB_I", "operator": "Benennen", "zielformulierung_schueler": "Ich kann Zaehler und Nenner benennen.", "zielformulierung_lehrer": "SuS benennen Zaehler und Nenner."},
                {"id": "LZ2", "anforderungsbereich": "AFB_II", "operator": "Berechnen", "zielformulierung_schueler": "Ich kann Brueche addieren.", "zielformulierung_lehrer": "SuS addieren Brueche."},
            ],
            "didaktische_reduktion": {
                "fokus_kernbotschaft": "Erst gleichnamig machen, dann Zaehler addieren.",
                "bewusst_weggelassen": ["Negative Brueche", "Doppelbrueche"],
                "sprachliche_leitlinien": {"max_wortanzahl_pro_satz": 14, "ansprache": "Du", "stil_hinweise": "Klar und motivierend."},
            },
            "zeit_und_mengenbudget": {
                "gesamt_minuten": 45,
                "einstieg_minuten": 5,
                "erarbeitung_minuten": 15,
                "uebung_und_test_minuten": 20,
                "sicherung_reflexion_minuten": 5,
                "max_woerter_lerntext_gesamt": 450,
                "anzahl_lernabschnitte": 2,
                "anzahl_kernaufgaben": 3,
                "begruendung_zeitrechnung": "Passend fuer Klasse 6 inkl. Handschrift.",
            },
            "abschnitts_bauplan": [
                {"abschnitt_nr": 1, "ueberschrift": "Gleichnamige Brueche", "zugeordnete_lernziele": ["LZ1"], "max_woerter": 200, "inhaltsfokus": "Zaehler und Nenner", "visualisierungs_typ": "svg"},
                {"abschnitt_nr": 2, "ueberschrift": "Ungleichnamige Brueche", "zugeordnete_lernziele": ["LZ2"], "max_woerter": 200, "inhaltsfokus": "Erweitern auf den Hauptnenner", "visualisierungs_typ": "schaubild_schritte"},
            ],
            "modus_spezifische_vorgaben": {
                "interaktiv_hinweise": "Sofort-Feedback aktiv.",
                "druckfaehig_hinweise": "Karofeld fuer Rechenwege.",
                "schreibfeld_standard": "karo",
            },
        },
        "LernmaterialInhalt": {
            "titel": "Brueche sicher addieren",
            "untertitel": "Mit Pizza-Stuecken zum Profi",
            "lernziele_schueler": ["Ich kann Zaehler und Nenner benennen.", "Ich kann Brueche addieren."],
            "einstieg": {
                "ueberschrift": "Die Pizza-Party",
                "story_oder_problemstellung": "Du isst eine halbe Pizza und spaeter noch ein Viertel.",
                "impulsfrage": "Wie viel Pizza hast du insgesamt gegessen?",
            },
            "abschnitte": [
                {
                    "nr": 1,
                    "ueberschrift": "Gleichnamige Brueche",
                    "inhalt_absaetze": ["Oben steht der **Zaehler**, unten der **Nenner**. Sind die Nenner gleich, addierst du nur die Zaehler."],
                    "merksatz": "Gleicher Nenner: Zaehler plus Zaehler, Nenner bleibt gleich!",
                    "alltagsbeispiel": {"titel": "Viertel-Pizza", "beschreibung": "1/4 + 2/4 = 3/4 Pizza."},
                    "visualisierung": {
                        "typ": "svg",
                        "titel": "Bruch-Schaubild",
                        "bildunterschrift": "Ein halber Kreis plus ein Viertel ergibt drei Viertel.",
                        "svg_code": '<svg viewBox="0 0 640 120" onload="alert(1)"><script>bad()</script><rect x="20" y="20" width="120" height="60" fill="#dbeafe" stroke="#1e293b" /><text x="45" y="55" font-size="14">3/4</text></svg>',
                        "schritte": [],
                        "tabelle_spalten": [],
                        "tabelle_zeilen": [],
                    },
                    "verstaendnis_kurzcheck": {"frage": "Was ergibt 1/5 + 2/5?", "antwort": "3/5"},
                },
                {
                    "nr": 2,
                    "ueberschrift": "Ungleichnamige Brueche",
                    "inhalt_absaetze": ["Sind die Nenner verschieden, erweiterst du zuerst auf den **Hauptnenner**."],
                    "merksatz": "Erst gleichnamig machen, dann addieren!",
                    "alltagsbeispiel": {"titel": "Halbe und Viertel", "beschreibung": "1/2 = 2/4, also 2/4 + 1/4 = 3/4."},
                    "visualisierung": {
                        "typ": "schaubild_schritte",
                        "titel": "In 2 Schritten zum Ergebnis",
                        "bildunterschrift": "Schrittfolge",
                        "svg_code": "",
                        "schritte": [
                            {"schritt_titel": "Erweitern", "beschreibung": "Gemeinsamen Nenner suchen."},
                            {"schritt_titel": "Addieren", "beschreibung": "Nur die Zaehler zusammenzaehlen."},
                        ],
                        "tabelle_spalten": [],
                        "tabelle_zeilen": [],
                    },
                    "verstaendnis_kurzcheck": {"frage": "Wie erweitert man 1/2 auf Viertel?", "antwort": "Mit 2 erweitern ergibt 2/4."},
                },
            ],
            "glossar": [
                {"begriff": "Zaehler", "erklaerung": "Obere Zahl im Bruch."},
                {"begriff": "Nenner", "erklaerung": "Untere Zahl im Bruch."},
            ],
            "zusammenfassung_spickzettel": [
                "Zaehler oben, Nenner unten.",
                "Gleichnamige Brueche: nur Zaehler addieren.",
                "Ungleichnamige Brueche: erst erweitern.",
            ],
        },
        "UebungenUndLernzielkontrolle": {
            "einleitungstext_aufgaben": "Bearbeite die Aufgaben sauber der Reihe nach.",
            "gesamt_punkte": 8,
            "aufgaben": [
                {
                    "id": "A1",
                    "titel": "Grundwissen",
                    "lernziel_ref": "LZ1",
                    "anforderungsbereich": "AFB_I",
                    "ist_zusatzaufgabe": False,
                    "punkte": 2,
                    "dauer_minuten": 3,
                    "typ": "multiple_choice",
                    "aufgabenstellung_interaktiv": "Waehle die richtige Antwort.",
                    "aufgabenstellung_druck": "Kreuze die richtige Antwort an.",
                    "mc_optionen": [
                        {"buchstabe": "A", "text": "3/4", "ist_korrekt": True, "feedback": "Richtig!"},
                        {"buchstabe": "B", "text": "2/6", "ist_korrekt": False, "feedback": "Nenner werden nicht addiert."},
                        {"buchstabe": "C", "text": "1/6", "ist_korrekt": False, "feedback": "Pruefe das Erweitern."},
                    ],
                    "lueckentext_daten": {"text_mit_platzhaltern": "", "luecken": [], "zusatz_ablenker_woerter": []},
                    "zuordnung_paare": [],
                    "reihenfolge_elemente": [],
                    "richtig_falsch_aussagen": [],
                    "freitext_daten": {"schreibfeld_typ": "karo", "druck_zeilen_anzahl": 3, "selbstcheck_kriterien": []},
                    "hilfekarten": ["Erweitere 1/2 auf Viertel."],
                    "loesung": {"kurzloesung_schueler": "A (3/4)", "erwartungshorizont_lehrer": "Option A.", "punkteverteilung": "2 P.", "typischer_stolperstein": "Nenner addiert."},
                },
                {
                    "id": "A2",
                    "titel": "Merksatz ergaenzen",
                    "lernziel_ref": "LZ1",
                    "anforderungsbereich": "AFB_I",
                    "ist_zusatzaufgabe": False,
                    "punkte": 2,
                    "dauer_minuten": 4,
                    "typ": "lueckentext",
                    "aufgabenstellung_interaktiv": "Ergaenze den fehlenden Begriff.",
                    "aufgabenstellung_druck": "Schreibe den fehlenden Begriff in die Luecke.",
                    "mc_optionen": [],
                    "lueckentext_daten": {
                        "text_mit_platzhaltern": "Bei gleichen Nennern addiert man nur den {1}.",
                        "luecken": [{"nr": 1, "korrekte_antwort": "Zaehler", "akzeptierte_synonyme": ["Zähler"]}],
                        "zusatz_ablenker_woerter": ["Nenner"],
                    },
                    "zuordnung_paare": [],
                    "reihenfolge_elemente": [],
                    "richtig_falsch_aussagen": [],
                    "freitext_daten": {"schreibfeld_typ": "linien", "druck_zeilen_anzahl": 3, "selbstcheck_kriterien": []},
                    "hilfekarten": ["Schau in Merksatz 1."],
                    "loesung": {"kurzloesung_schueler": "Zaehler", "erwartungshorizont_lehrer": "Zaehler.", "punkteverteilung": "2 P.", "typischer_stolperstein": "Verwechslung mit Nenner."},
                },
                {
                    "id": "A3",
                    "titel": "Rechenweg aufschreiben",
                    "lernziel_ref": "LZ2",
                    "anforderungsbereich": "AFB_II",
                    "ist_zusatzaufgabe": False,
                    "punkte": 4,
                    "dauer_minuten": 8,
                    "typ": "freitext",
                    "aufgabenstellung_interaktiv": "Berechne 1/2 + 1/4 mit Rechenweg.",
                    "aufgabenstellung_druck": "Berechne 1/2 + 1/4 im Karofeld mit vollstaendigem Rechenweg.",
                    "mc_optionen": [],
                    "lueckentext_daten": {"text_mit_platzhaltern": "", "luecken": [], "zusatz_ablenker_woerter": []},
                    "zuordnung_paare": [],
                    "reihenfolge_elemente": [],
                    "richtig_falsch_aussagen": [],
                    "freitext_daten": {"schreibfeld_typ": "karo", "druck_zeilen_anzahl": 5, "selbstcheck_kriterien": ["1/2 zu 2/4 erweitert", "Ergebnis 3/4"]},
                    "hilfekarten": ["Der Hauptnenner ist 4."],
                    "loesung": {"kurzloesung_schueler": "2/4 + 1/4 = 3/4", "erwartungshorizont_lehrer": "Erweitern + Addieren.", "punkteverteilung": "2 P. Erweitern, 2 P. Ergebnis.", "typischer_stolperstein": "2/6 gerechnet."},
                },
                {
                    "id": "Z1",
                    "titel": "Knobel-Pizza",
                    "lernziel_ref": "LZ2",
                    "anforderungsbereich": "AFB_III",
                    "ist_zusatzaufgabe": True,
                    "punkte": 2,
                    "dauer_minuten": 5,
                    "typ": "freitext",
                    "aufgabenstellung_interaktiv": "Berechne 1/2 + 1/4 + 1/4.",
                    "aufgabenstellung_druck": "Berechne 1/2 + 1/4 + 1/4 im Karofeld.",
                    "mc_optionen": [],
                    "lueckentext_daten": {"text_mit_platzhaltern": "", "luecken": [], "zusatz_ablenker_woerter": []},
                    "zuordnung_paare": [],
                    "reihenfolge_elemente": [],
                    "richtig_falsch_aussagen": [],
                    "freitext_daten": {"schreibfeld_typ": "karo", "druck_zeilen_anzahl": 4, "selbstcheck_kriterien": ["Ergebnis 1 Ganzes"]},
                    "hilfekarten": [],
                    "loesung": {"kurzloesung_schueler": "4/4 = 1", "erwartungshorizont_lehrer": "Ein Ganzes.", "punkteverteilung": "2 Bonus-P.", "typischer_stolperstein": "Nicht gekuerzt."},
                },
            ],
            "bewertungsschluessel": [
                {"stufe": "Super", "ab_prozent": 85, "rueckmeldung": "Klasse gemacht!"},
                {"stufe": "Gut", "ab_prozent": 60, "rueckmeldung": "Solide Basis!"},
                {"stufe": "Weiter ueben", "ab_prozent": 0, "rueckmeldung": "Schau dir die Merksaetze noch einmal an."},
            ],
            "selbstreflexion_aussagen": ["Ich kann Zaehler und Nenner unterscheiden.", "Ich kann Brueche erweitern."],
            "lehrer_didaktik_hinweise": {
                "unterrichtseinsatz": "Fuer 45 Min. geeignet.",
                "differenzierung_tipps": "Hilfekarten auslegen.",
                "haeufige_fehlerquellen": "Nenner addieren.",
            },
        },
        "ValidierungsberichtPruefer": {
            "freigabe": True,
            "qualitaets_score_0_bis_100": 95,
            "pruefpunkte": {
                "faktentreue_ok": True,
                "sprachniveau_altersgerecht_ok": True,
                "zeit_und_wortbudget_ok": True,
                "reduktion_eingehalten_ok": True,
                "ausgabe_modus_regeln_ok": True,
                "musterloesungen_korrekt_ok": True,
            },
            "gefundene_maengel": [],
            "staerken": ["Klarer Aufbau."],
        },
        "ValidierungsberichtSchuelerSimulator": {
            "persona": "Tom, 11 Jahre, 6. Klasse Gymnasium",
            "alle_kernaufgaben_mit_text_loesbar": True,
            "geschaetzte_echte_dauer_minuten": 40,
            "aufgaben_durchlauf": [
                {"aufgabe_id": "A1", "formulierte_schueler_antwort": "A", "empfundene_schwierigkeit": "leicht", "fehlt_wissen_im_lerntext": False, "kommentar": "Klar."},
            ],
            "unverstaendliche_stellen": [],
            "konkrete_verbesserungswuensche": [],
        },
    }


def _start_mock_llama() -> tuple[ThreadingHTTPServer, str]:
    payloads = _sample_payloads()

    class MockLlamaHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            if self.path == "/v1/models":
                body = json.dumps({"data": [{"id": "mock-qwen-32b.gguf"}]}).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(HTTPStatus.NOT_FOUND)
            self.end_headers()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            schema_name = req.get("response_format", {}).get("json_schema", {}).get("name", "")
            result_obj = payloads[schema_name]
            resp = {"choices": [{"message": {"content": json.dumps(result_obj, ensure_ascii=False)}}]}
            body = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), MockLlamaHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}/v1"


class TestPipelineAndWebApp(unittest.TestCase):
    def test_full_pipeline_and_webapp_endpoints(self) -> None:
        mock_srv, mock_url = _start_mock_llama()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                cfg_path = tmp_path / "config.json"
                cfg = dict(DEFAULT_CONFIG)
                cfg["llm_base_url"] = mock_url
                cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

                # 1. Test LlamaCppClient connection
                client = LlamaCppClient(base_url=mock_url)
                conn = client.test_connection()
                self.assertTrue(conn["ok"])
                self.assertEqual(conn["active_model"], "mock-qwen-32b.gguf")

                # 2. Run full 6-phase pipeline in mode 'beides'
                events: list[dict] = []
                res = run_pipeline(
                    raw_params={
                        "thema": "Bruchrechnung Addition",
                        "fach": "Mathematik",
                        "schuljahr": 6,
                        "schultyp": "Gymnasium",
                        "lerndauer_minuten": 45,
                        "ausgabe_modus": "beides",
                        "web_recherche": "aus",
                    },
                    config=cfg,
                    on_event=events.append,
                    output_root=tmp_path / "output",
                    try_pdf=False,
                )
                self.assertEqual(res["quality_score"], 95)
                self.assertIn("interaktiv_schueler.html", res["generated_files"])
                self.assertIn("druck_arbeitsblatt_schueler.html", res["generated_files"])

                # Verify SVG XSS was sanitized and CSP header is present
                inter_html = (Path(res["package_dir"]) / "interaktiv_schueler.html").read_text(encoding="utf-8")
                self.assertIn("Content-Security-Policy", inter_html)
                self.assertNotIn("<script>bad()</script>", inter_html)
                self.assertNotIn('onload="alert(1)"', inter_html)

                # 3. Probe Web-UI server endpoints
                web_srv, _ = create_server(
                    host="127.0.0.1",
                    port=0,
                    output_root=tmp_path / "output",
                    config_path=cfg_path,
                )
                threading.Thread(target=web_srv.serve_forever, daemon=True).start()
                base = f"http://127.0.0.1:{web_srv.server_port}"
                try:
                    with urllib.request.urlopen(f"{base}/") as r:
                        self.assertEqual(r.status, 200)
                        self.assertIn("LernApp", r.read().decode("utf-8"))

                    with urllib.request.urlopen(f"{base}/api/llm/test") as r:
                        data = json.loads(r.read().decode("utf-8"))
                        self.assertTrue(data["ok"])

                    with urllib.request.urlopen(f"{base}/api/packages") as r:
                        pkgs = json.loads(r.read().decode("utf-8"))["packages"]
                        self.assertEqual(len(pkgs), 1)
                        pkg_name = pkgs[0]["package_name"]

                    with urllib.request.urlopen(f"{base}/api/packages/{pkg_name}/zip") as r:
                        zdata = r.read()
                        with zipfile.ZipFile(Path(tmp_path / "dl.zip").write_bytes(zdata) and tmp_path / "dl.zip") as zf:
                            self.assertIn("interaktiv_schueler.html", zf.namelist())

                    # Path traversal must be rejected
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(f"{base}/files/..%2F..%2Fconfig.json")
                    self.assertIn(ctx.exception.code, (400, 404))
                finally:
                    web_srv.shutdown()
                    web_srv.server_close()
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()


if __name__ == "__main__":
    unittest.main()
