"""Main deterministic package builder: validates JSON artifacts and renders HTML/PDF outputs."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from renderer.pdf_export import export_directory_pdfs
from renderer.render_interactive import ASSETS_DIR, build_interactive_files
from renderer.render_printable import build_printable_files
from schemas.validator import (
    check_domain_invariants,
    count_material_words,
    load_schema,
    normalize_input_params,
    validate_against_schema,
)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_hub_index(
    pkg_dir: Path,
    params: dict[str, Any],
    didactics: dict[str, Any],
    material: dict[str, Any],
    assessment: dict[str, Any],
    generated_files: list[Path],
    val_summary: dict[str, Any] | None = None,
) -> Path:
    css = (ASSETS_DIR / "interactive.css").read_text(encoding="utf-8")
    file_names = {p.name for p in generated_files}

    links_html: list[str] = []
    catalog = [
        (
            "interaktiv_schueler.html",
            "Interaktives Lernmodul (Schueler-App)",
            "Eigenstaendige Offline-Web-App mit Abschnitten, Sofort-Feedback, Tipp-Stufen und Auswertung.",
        ),
        (
            "interaktiv_lehrer_uebersicht.html",
            "Lehrer-Begleitblatt (Interaktiv)",
            "Didaktischer Kommentar, Lernziele (AFB I-III) und Musterloesungen.",
        ),
        (
            "druck_arbeitsblatt_schueler.pdf",
            "Schueler-Arbeitsblatt (Fertiges DIN-A4-PDF)",
            "Direkt druck- und kopierfertiges Arbeitsblatt inkl. Schreiblinien/Karofeldern.",
        ),
        (
            "druck_arbeitsblatt_schueler.html",
            "Schueler-Arbeitsblatt (DIN-A4-Druckvorschau HTML)",
            "Druckoptimierte HTML-Ansicht mit Druck-Button.",
        ),
        (
            "druck_hilfekarten.pdf",
            "Gestufte Hilfekarten / Scaffolding (PDF)",
            "Ausschneidbare Tipp-Karten fuer die Hilfestation im Klassenzimmer.",
        ),
        (
            "druck_hilfekarten.html",
            "Gestufte Hilfekarten (HTML-Druckvorschau)",
            "Druckoptimierte Ansicht der gestuften Tipp-Karten.",
        ),
        (
            "druck_lehrer_loesungsheft.pdf",
            "Lehrer-Loesungsheft & Erwartungshorizont (PDF)",
            "Vollstaendige Musterloesungen, Punkteverteilung, Fehlvorstellungen & Bewertungsschluessel.",
        ),
        (
            "druck_lehrer_loesungsheft.html",
            "Lehrer-Loesungsheft (HTML-Druckvorschau)",
            "Druckoptimierte Ansicht des Lehrer-Loesungshefts.",
        ),
    ]

    for fname, label, desc in catalog:
        if fname in file_names or (pkg_dir / fname).is_file():
            links_html.append(
                f'<a href="{html.escape(fname)}" style="text-decoration:none;color:inherit;display:block;">'
                f'<div class="card" style="margin-bottom:0.75rem;border-left:4px solid #2563eb;">'
                f'<div style="font-weight:700;color:#1d4ed8;font-size:1.05rem;">{html.escape(label)} &rarr;</div>'
                f'<div style="font-size:0.9rem;color:#475569;margin-top:0.2rem;">{html.escape(desc)}</div>'
                f"</div></a>"
            )

    val_block = ""
    if val_summary:
        critic = val_summary.get("critic", {})
        student = val_summary.get("student", {})
        val_block = f"""
        <section class="card" style="border-left:4px solid #15803d;">
          <h2 style="margin-top:0;font-size:1.15rem;">Qualitaetspruefung (Quality Gate)</h2>
          <p><strong>Fach- &amp; Didaktik-Pruefer:</strong> Score {critic.get("qualitaets_score_0_bis_100", "-")}/100 &middot; Freigabe: {"Ja" if critic.get("freigabe") else "Nachgebessert"} &middot; Iterationen: {val_summary.get("iterations", 1)}</p>
          <p style="margin-bottom:0;"><strong>Schueler-Simulator ({html.escape(str(student.get("persona", "")))}):</strong> Alle Kernaufgaben mit Text loesbar: {"Ja" if student.get("alle_kernaufgaben_mit_text_loesbar") else "Geprueft"} &middot; Geschaetzte Bearbeitungsdauer: ca. {student.get("geschaetzte_echte_dauer_minuten", "-")} Min.</p>
        </section>
        """

    words = count_material_words(material)
    hub_html = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <title>Lernpaket-Uebersicht – {html.escape(material.get("titel", ""))}</title>
  <style>{css}</style>
</head>
<body>
  <header class="app-header">
    <div class="container">
      <div class="meta-badges">
        <span class="badge">Modus: {html.escape(params["ausgabe_modus"])}</span>
        <span class="badge">{html.escape(params["fach"])} &middot; {params["schuljahr"]}. Klasse ({html.escape(params["schultyp"])})</span>
        <span class="badge">Zielzeit: {params["lerndauer_minuten"]} Min. &middot; Textumfang: {words} Woerter</span>
      </div>
      <h1 class="app-title">{html.escape(material.get("titel", ""))}</h1>
      <p class="app-subtitle">Kontext: {html.escape(params.get("kontext", ""))} &middot; Differenzierung: {html.escape(params.get("differenzierung", ""))}</p>
    </div>
  </header>
  <main class="container">
    {val_block}
    <h2 style="margin:0.5rem 0 0.85rem;">Generierte Materialien in diesem Paket</h2>
    {"".join(links_html)}
  </main>
</body>
</html>
"""
    idx_path = pkg_dir / "index.html"
    idx_path.write_text(hub_html, encoding="utf-8")
    return idx_path


def build_package(pkg_dir: Path, try_pdf: bool = True) -> dict[str, Any]:
    params = normalize_input_params(read_json(pkg_dir / "input_params.json"))
    facts = read_json(pkg_dir / "facts.json")
    didactics = read_json(pkg_dir / "didactics.json")
    material = read_json(pkg_dir / "material.json")
    assessment = read_json(pkg_dir / "assessment.json")

    schema_checks = [
        ("facts.json", facts, "facts.schema.json"),
        ("didactics.json", didactics, "didactics.schema.json"),
        ("material.json", material, "material.schema.json"),
        ("assessment.json", assessment, "assessment.schema.json"),
    ]
    all_errors: list[str] = []
    for label, data, sname in schema_checks:
        errs = validate_against_schema(data, load_schema(sname), path=label)
        all_errors.extend(errs)

    if all_errors:
        raise ValueError("Schema-Validierungsfehler:\n- " + "\n- ".join(all_errors))

    invariant_warnings = check_domain_invariants(params, didactics, material, assessment)

    mode = params["ausgabe_modus"]
    generated: list[Path] = []

    if mode in ("interaktiv", "beides"):
        generated.extend(
            build_interactive_files(
                pkg_dir, params, facts, didactics, material, assessment
            )
        )

    if mode in ("druckfaehig", "beides"):
        generated.extend(
            build_printable_files(
                pkg_dir, params, facts, didactics, material, assessment
            )
        )
        if try_pdf:
            generated.extend(export_directory_pdfs(pkg_dir))

    val_path = pkg_dir / "validation_summary.json"
    val_summary = read_json(val_path) if val_path.is_file() else None
    idx_path = build_hub_index(
        pkg_dir, params, didactics, material, assessment, generated, val_summary
    )
    generated.insert(0, idx_path)

    return {
        "package_dir": str(pkg_dir),
        "ausgabe_modus": mode,
        "generated_files": [str(p.name) for p in generated],
        "invariant_warnings": invariant_warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Lernmaterial HTML/PDF package.")
    parser.add_argument("package_dir", help="Path to folder containing JSON artifacts")
    parser.add_argument(
        "--no-pdf", action="store_true", help="Skip headless browser PDF generation"
    )
    args = parser.parse_args()

    res = build_package(Path(args.package_dir).resolve(), try_pdf=not args.no_pdf)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
