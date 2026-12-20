"""Multi-Agenten-Workflow zur Erstellung qualitaetsgesicherter Lernmaterialien (run_workflow)."""

import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(WORKSPACES[0]).resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from renderer.build_package import build_package
from schemas.validator import (
    check_domain_invariants,
    count_material_words,
    load_schema,
    normalize_input_params,
)


def agent_schema(schema_file: str) -> dict:
    schema = dict(load_schema(schema_file))
    schema.pop("$schema", None)
    return schema


def read_prompt(filename: str) -> str:
    return (ROOT / "prompts" / filename).read_text(encoding="utf-8")


def slugify(value: str) -> str:
    s = value.lower()
    for k, v in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(k, v)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:42] or "lerneinheit"


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_checkpoint(path: Path, force_regen: bool) -> dict | None:
    if not force_regen and path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def strip_solutions_for_student(assessment: dict, ausgabe_modus: str) -> dict:
    """Create a solution-free student view so the Student-Simulator cannot see answers."""
    tasks_blinded = []
    for t in assessment.get("aufgaben", []):
        entry = {
            "id": t["id"],
            "titel": t["titel"],
            "anforderungsbereich": t["anforderungsbereich"],
            "ist_zusatzaufgabe": t["ist_zusatzaufgabe"],
            "punkte": t["punkte"],
            "dauer_minuten": t["dauer_minuten"],
            "typ": t["typ"],
            "aufgabenstellung": (
                t["aufgabenstellung_druck"]
                if ausgabe_modus == "druckfaehig"
                else t["aufgabenstellung_interaktiv"]
            ),
            "aufgabenstellung_druck": t["aufgabenstellung_druck"],
            "hilfekarten": t.get("hilfekarten", []),
        }
        ttype = t["typ"]
        if ttype == "multiple_choice":
            entry["antwort_optionen"] = [
                {"buchstabe": o["buchstabe"], "text": o["text"]}
                for o in t.get("mc_optionen", [])
            ]
        elif ttype == "lueckentext":
            ld = t.get("lueckentext_daten", {})
            words = sorted(
                [b["korrekte_antwort"] for b in ld.get("luecken", [])]
                + list(ld.get("zusatz_ablenker_woerter", [])),
                key=lambda w: w.lower(),
            )
            entry["lueckentext"] = ld.get("text_mit_platzhaltern", "")
            entry["wortspeicher"] = words
        elif ttype == "zuordnung":
            pairs = t.get("zuordnung_paare", [])
            entry["spalte_links"] = [p["links"] for p in pairs]
            entry["spalte_rechts_gemischt"] = sorted(
                [p["rechts"] for p in pairs], key=lambda s: s.lower()
            )
        elif ttype == "reihenfolge":
            elems = list(t.get("reihenfolge_elemente", []))
            shuffled = sorted(elems, key=lambda s: (len(s) % 5, s.lower()))
            if shuffled == elems and len(shuffled) > 1:
                shuffled[0], shuffled[1] = shuffled[1], shuffled[0]
            entry["elemente_gemischt"] = shuffled
        elif ttype == "richtig_falsch":
            entry["aussagen"] = [
                s["aussage"] for s in t.get("richtig_falsch_aussagen", [])
            ]
        elif ttype == "freitext":
            entry["freitext_vorgaben"] = t.get("freitext_daten", {})
        tasks_blinded.append(entry)

    return {
        "einleitungstext_aufgaben": assessment.get("einleitungstext_aufgaben", ""),
        "gesamt_punkte": assessment.get("gesamt_punkte", 0),
        "aufgaben": tasks_blinded,
    }


# ---------------------------------------------------------------------------
# 0. Eingabeparameter validieren & Zielordner vorbereiten
# ---------------------------------------------------------------------------
raw_args = args if isinstance(args, dict) else {}
params = normalize_input_params(raw_args)

today = datetime.date.today().isoformat()
folder_name = f"{today}_{slugify(params['fach'])}_kl{params['schuljahr']}_{slugify(params['thema'])}"
out_dir = ROOT / "output" / folder_name
out_dir.mkdir(parents=True, exist_ok=True)
save_json(out_dir / "input_params.json", params)

log(
    f"Starte Lernpaket-Generierung: '{params['thema']}' ({params['fach']}, "
    f"Kl. {params['schuljahr']} {params['schultyp']}, {params['lerndauer_minuten']} Min., "
    f"Modus: {params['ausgabe_modus']}) -> {out_dir}"
)

NO_FS_TOOLS_NOTE = (
    "\n\nWICHTIG FUER DEINE AUSFUEHRUNG: Alle benoetigten Daten stehen vollstaendig "
    "in diesem Prompt. Schreibe oder editiere KEINE Dateien auf der Festplatte und fuehre "
    "keine Shell-Befehle aus, sondern gib dein strukturiertes JSON-Ergebnis direkt ueber "
    "das `finish`-Tool zurueck."
)

force_regen = bool(params.get("neu_generieren", False))

# ---------------------------------------------------------------------------
# Phase 1: Recherche-Agent
# ---------------------------------------------------------------------------
phase("1. Fachrecherche & Lebensweltbezug")
facts = load_checkpoint(out_dir / "facts.json", force_regen)
if facts is not None:
    log("Checkpoint geladen: facts.json")
else:
    research_prompt = (
        f"{read_prompt('01_researcher.md')}\n\n"
        f"## Zielparameter (`input_params`)\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n"
        "\nHinweis: Du darfst bei Bedarf `search_web` nutzen, um Fakten abzusichern. "
        "Schreibe keine Dateien auf die Festplatte, sondern liefere das JSON direkt per `finish`."
    )
    facts = await agent(
        research_prompt,
        schema=agent_schema("facts.schema.json"),
        role="1. Recherche-Agent",
    )
    save_json(out_dir / "facts.json", facts)
log(
    f"Faktenbasis bereit: {len(facts['gesicherte_fakten'])} Fakten, "
    f"{len(facts['typische_fehlvorstellungen'])} Fehlvorstellungen."
)

# ---------------------------------------------------------------------------
# Phase 2: Didaktik-Architekt
# ---------------------------------------------------------------------------
phase("2. Didaktischer Bauplan & Zeitbudget")
didactics = load_checkpoint(out_dir / "didactics.json", force_regen)
if didactics is not None:
    log("Checkpoint geladen: didactics.json")
else:
    didactics_prompt = (
        f"{read_prompt('02_didactics_architect.md')}\n\n"
        f"## Zielparameter (`input_params`)\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Gepruefte Faktenbasis (`facts.json`)\n```json\n{json.dumps(facts, indent=2, ensure_ascii=False)}\n```"
        f"{NO_FS_TOOLS_NOTE}"
    )
    didactics = await agent(
        didactics_prompt,
        schema=agent_schema("didactics.schema.json"),
        role="2. Didaktik-Architekt",
    )
    save_json(out_dir / "didactics.json", didactics)
zb = didactics["zeit_und_mengenbudget"]
log(
    f"Bauplan bereit: {len(didactics['lernziele'])} Lernziele, "
    f"Wortlimit {zb['max_woerter_lerntext_gesamt']} Woerter, "
    f"{zb['anzahl_kernaufgaben']} Kernaufgaben."
)

# ---------------------------------------------------------------------------
# Phase 3: Material- & Medien-Agent
# ---------------------------------------------------------------------------
phase("3. Lernmaterial & Visualisierungen")
material = load_checkpoint(out_dir / "material.json", force_regen)
if material is not None:
    log("Checkpoint geladen: material.json")
else:
    material_prompt = (
        f"{read_prompt('03_material_author.md')}\n\n"
        f"## Zielparameter (`input_params`)\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Gepruefte Faktenbasis (`facts.json`)\n```json\n{json.dumps(facts, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Verbindlicher Didaktischer Bauplan (`didactics.json`)\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```"
        f"{NO_FS_TOOLS_NOTE}"
    )
    material = await agent(
        material_prompt,
        schema=agent_schema("material.schema.json"),
        role="3. Material- & Medien-Autor",
    )
    save_json(out_dir / "material.json", material)
log(
    f"Lerntext bereit: {len(material['abschnitte'])} Abschnitte, "
    f"{count_material_words(material)} Woerter, {len(material['glossar'])} Glossarbegriffe."
)

# ---------------------------------------------------------------------------
# Phase 4: Test- & Differenzierungs-Agent
# ---------------------------------------------------------------------------
phase("4. Uebungen, Differenzierung & Erwartungshorizont")
assessment = load_checkpoint(out_dir / "assessment.json", force_regen)
if assessment is not None:
    log("Checkpoint geladen: assessment.json")
else:
    assessment_prompt = (
        f"{read_prompt('04_assessment_designer.md')}\n\n"
        f"## Zielparameter (`input_params`)\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Fakten & Fehlvorstellungen (`facts.json`)\n```json\n{json.dumps(facts, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Didaktischer Bauplan (`didactics.json`)\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Erstelltes Schueler-Lernmaterial (`material.json`)\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```"
        f"{NO_FS_TOOLS_NOTE}"
    )
    assessment = await agent(
        assessment_prompt,
        schema=agent_schema("assessment.schema.json"),
        role="4. Test- & Differenzierungs-Designer",
    )
    save_json(out_dir / "assessment.json", assessment)
log(
    f"Aufgabenpaket bereit: {len(assessment['aufgaben'])} Aufgaben, "
    f"{assessment['gesamt_punkte']} Pflichtpunkte."
)

# ---------------------------------------------------------------------------
# Phase 5: Paralleles Quality Gate + Gezielte Revisionsschleife (max. 2x)
# ---------------------------------------------------------------------------
MAX_REVISIONS = 2
iteration = 0
critic_report = {}
student_report = {}

while True:
    iteration += 1
    phase(f"5. Quality Gate – Durchlauf {iteration}")

    invariant_issues = check_domain_invariants(params, didactics, material, assessment)
    invariant_note = (
        "Automatische Regelpruefung ohne Befund."
        if not invariant_issues
        else "ACHTUNG – Automatische Regelpruefung meldet folgende Verstoesse:\n- "
        + "\n- ".join(invariant_issues)
    )

    critic_prompt = (
        f"{read_prompt('05a_didactic_critic.md')}\n\n"
        f"## Automatischer Vorab-Check\n{invariant_note}\n"
        f"Aktuelle Wortanzahl im Lerntext: {count_material_words(material)} Woerter "
        f"(Soll-Limit laut Bauplan: {zb['max_woerter_lerntext_gesamt']} Woerter).\n\n"
        f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Faktenbasis\n```json\n{json.dumps(facts, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Didaktischer Bauplan\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Lernmaterial\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Aufgaben & Musterloesungen\n```json\n{json.dumps(assessment, indent=2, ensure_ascii=False)}\n```"
        f"{NO_FS_TOOLS_NOTE}"
    )

    blinded_tasks = strip_solutions_for_student(assessment, params["ausgabe_modus"])
    student_prompt = (
        f"{read_prompt('05b_student_simulator.md')}\n\n"
        f"## Deine Rahmenbedingungen als Schueler/in\n"
        f"- Klassenstufe: {params['schuljahr']}. Klasse ({params['schultyp']})\n"
        f"- Fach: {params['fach']}\n"
        f"- Geplante Zeit: {params['lerndauer_minuten']} Minuten (Ausgabe-Modus: {params['ausgabe_modus']})\n"
        f"- Sprachniveau: {params['sprachniveau']}\n"
        f"- Dein erlaubtes Vorwissen: {params['vorwissen']}\n\n"
        f"## Dir vorliegendes Lernmaterial\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Dir vorliegende Aufgaben (ohne Loesungen!)\n```json\n{json.dumps(blinded_tasks, indent=2, ensure_ascii=False)}\n```"
        f"{NO_FS_TOOLS_NOTE}"
    )

    gate_specs = [
        (
            critic_prompt,
            agent_schema("validation_critic.schema.json"),
            f"5a. Fach- & Didaktik-Pruefer (Runde {iteration})",
        ),
        (
            student_prompt,
            agent_schema("validation_student.schema.json"),
            f"5b. Schueler-Simulator (Runde {iteration})",
        ),
    ]
    critic_report, student_report = await parallel(
        gate_specs,
        lambda spec: agent(spec[0], schema=spec[1], role=spec[2]),
    )

    serious_critic = [
        m
        for m in critic_report.get("gefundene_maengel", [])
        if m.get("schweregrad") in ("kritisch", "mittel")
    ]
    missing_knowledge = any(
        a.get("fehlt_wissen_im_lerntext")
        for a in student_report.get("aufgaben_durchlauf", [])
    )
    student_ok = (
        bool(student_report.get("alle_kernaufgaben_mit_text_loesbar"))
        and not missing_knowledge
    )
    gate_passed = (
        not invariant_issues
        and bool(critic_report.get("freigabe"))
        and not serious_critic
        and student_ok
    )

    log(
        f"Quality Gate Runde {iteration}: Score={critic_report.get('qualitaets_score_0_bis_100')}/100, "
        f"Pruefer-Freigabe={critic_report.get('freigabe')}, "
        f"Schueler-Loesbar={student_ok} (Dauer-Schaetzung: {student_report.get('geschaetzte_echte_dauer_minuten')} Min.), "
        f"Regelverstoesse={len(invariant_issues)}"
    )

    if gate_passed or iteration > MAX_REVISIONS:
        break

    # Gezielte Nachbesserung
    phase(f"5.{iteration} Gezielte Nachbesserung nach Quality Gate")
    feedback_bundle = {
        "automatische_regelverstoesse": invariant_issues,
        "pruefer_maengel": critic_report.get("gefundene_maengel", []),
        "schueler_unverstaendliche_stellen": student_report.get(
            "unverstaendliche_stellen", []
        ),
        "schueler_verbesserungswuensche": student_report.get(
            "konkrete_verbesserungswuensche", []
        ),
        "schueler_aufgaben_probleme": [
            a
            for a in student_report.get("aufgaben_durchlauf", [])
            if a.get("fehlt_wissen_im_lerntext")
            or a.get("empfundene_schwierigkeit") in ("schwer", "unklar_oder_unloesbar")
        ],
    }

    needs_material_update = (
        any(m.get("ziel_komponente") == "material" for m in serious_critic)
        or not student_ok
        or bool(student_report.get("unverstaendliche_stellen"))
        or any("Wortbudget" in issue for issue in invariant_issues)
    )

    if needs_material_update:
        rev_mat_prompt = (
            f"{read_prompt('03_material_author.md')}\n\n"
            f"## KORREKTURAUFTRAG AUS DEM QUALITY GATE (Runde {iteration})\n"
            f"Behebe gezielt alle folgenden Kritikpunkte im Lernmaterial:\n"
            f"```json\n{json.dumps(feedback_bundle, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Didaktischer Bauplan\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Bisheriges Lernmaterial (`material.json`)\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```"
            f"{NO_FS_TOOLS_NOTE}"
        )
        material = await agent(
            rev_mat_prompt,
            schema=agent_schema("material.schema.json"),
            role=f"3R. Material-Ueberarbeitung (Runde {iteration})",
        )
        save_json(out_dir / "material.json", material)

    rev_ass_prompt = (
        f"{read_prompt('04_assessment_designer.md')}\n\n"
        f"## KORREKTURAUFTRAG AUS DEM QUALITY GATE (Runde {iteration})\n"
        f"Behebe gezielt alle Aufgaben-, Modus-, Differenzierungs- und Loesungsmaengel "
        f"und stelle sicher, dass alle Aufgaben 100 % zum (ggf. aktualisierten) Lerntext passen:\n"
        f"```json\n{json.dumps(feedback_bundle, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Didaktischer Bauplan\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Aktuelles Lernmaterial (`material.json`)\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```\n\n"
        f"## Bisherige Aufgaben (`assessment.json`)\n```json\n{json.dumps(assessment, indent=2, ensure_ascii=False)}\n```"
        f"{NO_FS_TOOLS_NOTE}"
    )
    assessment = await agent(
        rev_ass_prompt,
        schema=agent_schema("assessment.schema.json"),
        role=f"4R. Aufgaben-Ueberarbeitung (Runde {iteration})",
    )
    save_json(out_dir / "assessment.json", assessment)

validation_summary = {
    "iterations": iteration,
    "critic": critic_report,
    "student": student_report,
}
save_json(out_dir / "validation_summary.json", validation_summary)

# ---------------------------------------------------------------------------
# Phase 6: Deterministisches Rendering & Paket-Export
# ---------------------------------------------------------------------------
phase("6. HTML- & DIN-A4-Druck-Rendering")
export_info = build_package(out_dir, try_pdf=True)
log("Export erfolgreich abgeschlossen:", json.dumps(export_info, ensure_ascii=False))
print(json.dumps(export_info, indent=2, ensure_ascii=False))
