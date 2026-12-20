"""Standalone 6-phase multi-agent learning material pipeline for local llama.cpp."""

from __future__ import annotations

import datetime
import json
import re
import threading
from pathlib import Path
from typing import Any, Callable

from core.config import ROOT_DIR, load_config
from core.llm_client import LlamaCppClient
from core.web_research import gather_educational_context
from renderer.build_package import build_package
from schemas.validator import (
    check_domain_invariants,
    count_material_words,
    load_schema,
    normalize_input_params,
)

EventCallback = Callable[[dict[str, Any]], None]


class PipelineCancelled(RuntimeError):
    """Raised when the user cancels a running generation job."""


def slugify(value: str) -> str:
    s = value.lower()
    for k, v in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(k, v)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:42] or "lerneinheit"


def _read_prompt(filename: str) -> str:
    return (ROOT_DIR / "prompts" / filename).read_text(encoding="utf-8")


def _save_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _load_checkpoint(path: Path, force_regen: bool) -> dict[str, Any] | None:
    if not force_regen and path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def strip_solutions_for_student(assessment: dict[str, Any], ausgabe_modus: str) -> dict[str, Any]:
    """Build a solution-free student view so Agent 5b cannot see answers."""
    tasks_blinded = []
    for t in assessment.get("aufgaben", []):
        entry: dict[str, Any] = {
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


def _check_cancel(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise PipelineCancelled("Erstellung wurde vom Nutzer abgebrochen.")


def run_pipeline(
    raw_params: dict[str, Any],
    config: dict[str, Any] | None = None,
    client: LlamaCppClient | None = None,
    on_event: EventCallback | None = None,
    cancel_event: threading.Event | None = None,
    output_root: Path | None = None,
    try_pdf: bool = True,
) -> dict[str, Any]:
    """Execute all 6 phases + Quality Gate revision loop + HTML/PDF export."""
    cfg = config if config is not None else load_config()
    params = normalize_input_params(raw_params)

    def emit(phase: str, progress: int, message: str, extra: dict[str, Any] | None = None) -> None:
        if on_event:
            payload = {"phase": phase, "progress": progress, "message": message}
            if extra:
                payload.update(extra)
            on_event(payload)

    llm = client or LlamaCppClient(
        base_url=cfg["llm_base_url"],
        model=cfg.get("llm_model", ""),
        api_key=cfg.get("llm_api_key", ""),
        temperature=cfg.get("temperature", 0.35),
        max_tokens=cfg.get("max_tokens", 6144),
        timeout_seconds=cfg.get("timeout_seconds", 300),
    )

    today = datetime.date.today().isoformat()
    folder_name = f"{today}_{slugify(params['fach'])}_kl{params['schuljahr']}_{slugify(params['thema'])}"
    base_out = output_root or (ROOT_DIR / "output")
    out_dir = base_out / folder_name
    out_dir.mkdir(parents=True, exist_ok=True)
    _save_json(out_dir / "input_params.json", params)

    force_regen = bool(params.get("neu_generieren", False))
    web_mode = params.get("web_recherche") or cfg.get("web_search_mode", "aus")
    allowed_domains = cfg.get("allowed_domains", [])
    max_revisions = int(cfg.get("max_revisions", 2))

    exclusions_block = ""
    if params.get("ausschluesse", "").strip():
        exclusions_block = (
            "\n\n## VERBINDLICHE AUSSCHLUESSE DES NUTZERS\n"
            f"Folgende Themen/Aufgabentypen duerfen NICHT vorkommen und muessen in "
            f"`bewusst_weggelassen` aufgenommen werden:\n{params['ausschluesse'].strip()}\n"
        )

    emit(
        "Start",
        5,
        f"Starte '{params['thema']}' ({params['fach']}, Kl. {params['schuljahr']} {params['schultyp']}, Modus: {params['ausgabe_modus']})",
        {"package_name": folder_name},
    )

    # ------------------------------------------------------------------
    # Phase 1: Recherche-Agent (+ optionale abgesicherte Web-Recherche)
    # ------------------------------------------------------------------
    _check_cancel(cancel_event)
    emit("1. Fachrecherche", 12, f"Starte Fachrecherche (Web-Recherche: {web_mode})...")
    facts = _load_checkpoint(out_dir / "facts.json", force_regen)
    if facts is not None:
        emit("1. Fachrecherche", 20, "Checkpoint geladen: facts.json")
    else:
        web_block, quellen_meta = gather_educational_context(
            params["thema"],
            params["fach"],
            int(params["schuljahr"]),
            web_mode,
            allowed_domains,
        )
        if quellen_meta:
            emit(
                "1. Fachrecherche",
                16,
                f"{len(quellen_meta)} abgesicherte Bildungsquelle(n) geladen.",
            )
        user_p1 = (
            f"## Zielparameter (`input_params`)\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```"
            f"{exclusions_block}"
        )
        if web_block:
            user_p1 += f"\n\n{web_block}"

        facts = llm.complete_json(
            system_prompt=_read_prompt("01_researcher.md"),
            user_prompt=user_p1,
            schema=load_schema("facts.schema.json"),
            schema_name="RechercheFaktenbasis",
        )
        if quellen_meta and not facts.get("quellen"):
            facts["quellen"] = quellen_meta
        _save_json(out_dir / "facts.json", facts)
        emit(
            "1. Fachrecherche",
            22,
            f"Faktenbasis erstellt ({len(facts['gesicherte_fakten'])} Fakten, {len(facts['typische_fehlvorstellungen'])} Fehlvorstellungen).",
        )

    # ------------------------------------------------------------------
    # Phase 2: Didaktik-Architekt
    # ------------------------------------------------------------------
    _check_cancel(cancel_event)
    emit("2. Didaktik-Architekt", 28, "Erstelle Lernziele (AFB I-III), Reduktion & Zeitbudget...")
    didactics = _load_checkpoint(out_dir / "didactics.json", force_regen)
    if didactics is not None:
        emit("2. Didaktik-Architekt", 35, "Checkpoint geladen: didactics.json")
    else:
        user_p2 = (
            f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```"
            f"{exclusions_block}\n\n"
            f"## Faktenbasis\n```json\n{json.dumps(facts, indent=2, ensure_ascii=False)}\n```"
        )
        didactics = llm.complete_json(
            system_prompt=_read_prompt("02_didactics_architect.md"),
            user_prompt=user_p2,
            schema=load_schema("didactics.schema.json"),
            schema_name="DidaktischerBauplan",
        )
        _save_json(out_dir / "didactics.json", didactics)
    zb = didactics["zeit_und_mengenbudget"]
    emit(
        "2. Didaktik-Architekt",
        38,
        f"Bauplan fertig: {len(didactics['lernziele'])} Lernziele, Wortlimit {zb['max_woerter_lerntext_gesamt']} Woerter, {zb['anzahl_kernaufgaben']} Kernaufgaben.",
    )

    # ------------------------------------------------------------------
    # Phase 3: Material- & Medien-Autor
    # ------------------------------------------------------------------
    _check_cancel(cancel_event)
    emit("3. Material-Autor", 44, "Verfasse Lerntext, Merksaetze, Glossar & Visualisierungen...")
    material = _load_checkpoint(out_dir / "material.json", force_regen)
    if material is not None:
        emit("3. Material-Autor", 54, "Checkpoint geladen: material.json")
    else:
        user_p3 = (
            f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```"
            f"{exclusions_block}\n\n"
            f"## Faktenbasis\n```json\n{json.dumps(facts, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Didaktischer Bauplan\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```"
        )
        material = llm.complete_json(
            system_prompt=_read_prompt("03_material_author.md"),
            user_prompt=user_p3,
            schema=load_schema("material.schema.json"),
            schema_name="LernmaterialInhalt",
        )
        _save_json(out_dir / "material.json", material)
    emit(
        "3. Material-Autor",
        56,
        f"Lerntext erstellt: {len(material['abschnitte'])} Abschnitte, {count_material_words(material)} Woerter.",
    )

    # ------------------------------------------------------------------
    # Phase 4: Test- & Differenzierungs-Designer
    # ------------------------------------------------------------------
    _check_cancel(cancel_event)
    emit("4. Test-Designer", 62, "Erstelle Aufgaben, gestufte Hilfekarten & Erwartungshorizont...")
    assessment = _load_checkpoint(out_dir / "assessment.json", force_regen)
    if assessment is not None:
        emit("4. Test-Designer", 70, "Checkpoint geladen: assessment.json")
    else:
        user_p4 = (
            f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```"
            f"{exclusions_block}\n\n"
            f"## Fakten & Fehlvorstellungen\n```json\n{json.dumps(facts, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Didaktischer Bauplan\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Lernmaterial\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```"
        )
        assessment = llm.complete_json(
            system_prompt=_read_prompt("04_assessment_designer.md"),
            user_prompt=user_p4,
            schema=load_schema("assessment.schema.json"),
            schema_name="UebungenUndLernzielkontrolle",
        )
        _save_json(out_dir / "assessment.json", assessment)
    emit(
        "4. Test-Designer",
        72,
        f"Aufgabenpaket erstellt: {len(assessment['aufgaben'])} Aufgaben, {assessment['gesamt_punkte']} Pflichtpunkte.",
    )

    # ------------------------------------------------------------------
    # Phase 5: Quality Gate (Pruefer + Schueler-Simulator, sequenziell fuer llama.cpp)
    # ------------------------------------------------------------------
    iteration = 0
    critic_report: dict[str, Any] = {}
    student_report: dict[str, Any] = {}

    while True:
        _check_cancel(cancel_event)
        iteration += 1
        invariant_issues = check_domain_invariants(params, didactics, material, assessment)
        invariant_note = (
            "Automatische Regelpruefung ohne Befund."
            if not invariant_issues
            else "ACHTUNG – Automatische Regelpruefung meldet Verstoesse:\n- "
            + "\n- ".join(invariant_issues)
        )

        emit("5. Quality Gate", 76, f"Durchlauf {iteration}: Fach- & Didaktik-Pruefer prueft...")
        user_critic = (
            f"## Automatischer Vorab-Check\n{invariant_note}\n"
            f"Aktuelle Wortanzahl: {count_material_words(material)} (Limit: {zb['max_woerter_lerntext_gesamt']})."
            f"{exclusions_block}\n\n"
            f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Faktenbasis\n```json\n{json.dumps(facts, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Didaktischer Bauplan\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Lernmaterial\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Aufgaben & Musterloesungen\n```json\n{json.dumps(assessment, indent=2, ensure_ascii=False)}\n```"
        )
        critic_report = llm.complete_json(
            system_prompt=_read_prompt("05a_didactic_critic.md"),
            user_prompt=user_critic,
            schema=load_schema("validation_critic.schema.json"),
            schema_name="ValidierungsberichtPruefer",
        )

        _check_cancel(cancel_event)
        emit("5. Quality Gate", 82, f"Durchlauf {iteration}: Schueler-Simulator loest Aufgaben Probe...")
        blinded_tasks = strip_solutions_for_student(assessment, params["ausgabe_modus"])
        user_student = (
            f"## Rahmenbedingungen\n"
            f"- Klassenstufe: {params['schuljahr']}. Klasse ({params['schultyp']})\n"
            f"- Fach: {params['fach']}\n"
            f"- Geplante Zeit: {params['lerndauer_minuten']} Min. (Modus: {params['ausgabe_modus']})\n"
            f"- Sprachniveau: {params['sprachniveau']}\n"
            f"- Erlaubtes Vorwissen: {params['vorwissen']}\n\n"
            f"## Lernmaterial\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Aufgaben (ohne Loesungen)\n```json\n{json.dumps(blinded_tasks, indent=2, ensure_ascii=False)}\n```"
        )
        student_report = llm.complete_json(
            system_prompt=_read_prompt("05b_student_simulator.md"),
            user_prompt=user_student,
            schema=load_schema("validation_student.schema.json"),
            schema_name="ValidierungsberichtSchuelerSimulator",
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

        score = critic_report.get("qualitaets_score_0_bis_100", 0)
        est_min = student_report.get("geschaetzte_echte_dauer_minuten", 0)
        emit(
            "5. Quality Gate",
            88,
            f"Runde {iteration}: Score {score}/100, Freigabe={critic_report.get('freigabe')}, "
            f"Schueler-Loesbar={student_ok} (ca. {est_min} Min.), Regelverstoesse={len(invariant_issues)}.",
            {"quality_score": score, "student_minutes": est_min},
        )

        if gate_passed or iteration > max_revisions:
            break

        # Targeted revision
        _check_cancel(cancel_event)
        emit("5. Nachbesserung", 84, f"Starte gezielte Ueberarbeitung (Runde {iteration})...")
        feedback_bundle = {
            "automatische_regelverstoesse": invariant_issues,
            "pruefer_maengel": critic_report.get("gefundene_maengel", []),
            "schueler_unverstaendliche_stellen": student_report.get("unverstaendliche_stellen", []),
            "schueler_verbesserungswuensche": student_report.get("konkrete_verbesserungswuensche", []),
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
            rev_mat_user = (
                f"## KORREKTURAUFTRAG (Runde {iteration})\n```json\n{json.dumps(feedback_bundle, indent=2, ensure_ascii=False)}\n```\n\n"
                f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
                f"## Didaktischer Bauplan\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```\n\n"
                f"## Bisheriges Lernmaterial\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```"
            )
            material = llm.complete_json(
                system_prompt=_read_prompt("03_material_author.md"),
                user_prompt=rev_mat_user,
                schema=load_schema("material.schema.json"),
                schema_name="LernmaterialInhalt",
            )
            _save_json(out_dir / "material.json", material)

        _check_cancel(cancel_event)
        rev_ass_user = (
            f"## KORREKTURAUFTRAG (Runde {iteration})\n```json\n{json.dumps(feedback_bundle, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Zielparameter\n```json\n{json.dumps(params, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Didaktischer Bauplan\n```json\n{json.dumps(didactics, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Aktuelles Lernmaterial\n```json\n{json.dumps(material, indent=2, ensure_ascii=False)}\n```\n\n"
            f"## Bisherige Aufgaben\n```json\n{json.dumps(assessment, indent=2, ensure_ascii=False)}\n```"
        )
        assessment = llm.complete_json(
            system_prompt=_read_prompt("04_assessment_designer.md"),
            user_prompt=rev_ass_user,
            schema=load_schema("assessment.schema.json"),
            schema_name="UebungenUndLernzielkontrolle",
        )
        _save_json(out_dir / "assessment.json", assessment)

    validation_summary = {
        "iterations": iteration,
        "critic": critic_report,
        "student": student_report,
    }
    _save_json(out_dir / "validation_summary.json", validation_summary)

    # ------------------------------------------------------------------
    # Phase 6: Deterministisches HTML- & DIN-A4-PDF-Rendering
    # ------------------------------------------------------------------
    _check_cancel(cancel_event)
    emit("6. Export", 94, "Erzeuge HTML-Module, DIN-A4-Arbeitsblaetter und PDFs...")
    export_info = build_package(out_dir, try_pdf=try_pdf)
    result = {
        "package_name": folder_name,
        "package_dir": str(out_dir),
        "titel": material.get("titel", params["thema"]),
        "words": count_material_words(material),
        "quality_score": critic_report.get("qualitaets_score_0_bis_100"),
        "student_minutes": student_report.get("geschaetzte_echte_dauer_minuten"),
        "ausgabe_modus": params["ausgabe_modus"],
        "generated_files": export_info["generated_files"],
        "invariant_warnings": export_info["invariant_warnings"],
    }
    emit("Fertig", 100, f"Lernpaket '{result['titel']}' erfolgreich erstellt!", {"result": result})
    return result
