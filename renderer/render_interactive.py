"""Builds self-contained interactive HTML5 learning modules (student + teacher overview)."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from renderer.svg_sanitizer import sanitize_svg

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

BOLD_RE = re.compile(r"\*\*(.+?)\*\*")


def fmt_inline(text: str, glossary: list[dict[str, str]] | None = None) -> str:
    """Escape HTML, convert **bold**, and optionally annotate first glossary hits."""
    escaped = html.escape(str(text or ""))
    escaped = BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    if glossary:
        for entry in glossary:
            term = entry.get("begriff", "").strip()
            expl = entry.get("erklaerung", "").strip()
            if len(term) >= 3 and expl:
                pattern = re.compile(rf"\b({re.escape(html.escape(term))})\b")
                tooltip = html.escape(f"{term}: {expl}", quote=True)
                escaped = pattern.sub(
                    rf'<span class="glossary-term" title="{tooltip}">\1</span>',
                    escaped,
                    count=1,
                )
    return escaped


def render_visual(vis: dict[str, Any]) -> str:
    vtype = vis.get("typ", "keine")
    if vtype == "keine":
        return ""

    title_html = (
        f'<div class="visual-title">{html.escape(vis.get("titel", ""))}</div>'
        if vis.get("titel")
        else ""
    )
    cap_html = (
        f'<div class="visual-caption">{html.escape(vis.get("bildunterschrift", ""))}</div>'
        if vis.get("bildunterschrift")
        else ""
    )

    body = ""
    if vtype == "svg" and vis.get("svg_code", "").strip():
        safe_svg = sanitize_svg(vis["svg_code"])
        if safe_svg:
            body = f'<div class="svg-container">{safe_svg}</div>'
    elif vtype == "schaubild_schritte" and vis.get("schritte"):
        items = []
        for idx, st in enumerate(vis["schritte"], start=1):
            items.append(
                f'<div class="step-item">'
                f'<span class="step-badge">{idx}</span>'
                f'<div><strong>{fmt_inline(st.get("schritt_titel", ""))}</strong><br>'
                f'{fmt_inline(st.get("beschreibung", ""))}</div>'
                f"</div>"
            )
        body = f'<div class="steps-flow">{"".join(items)}</div>'
    elif vtype == "vergleichstabelle" and vis.get("tabelle_spalten"):
        ths = "".join(f"<th>{fmt_inline(c)}</th>" for c in vis["tabelle_spalten"])
        rows = []
        for row in vis.get("tabelle_zeilen", []):
            tds = "".join(f"<td>{fmt_inline(cell)}</td>" for cell in row)
            rows.append(f"<tr>{tds}</tr>")
        body = f'<table class="comp-table"><thead><tr>{ths}</tr></thead><tbody>{"".join(rows)}</tbody></table>'

    if not body:
        return ""
    return f'<div class="visual-frame">{title_html}{body}{cap_html}</div>'


def render_task_interactive(task: dict[str, Any], idx: int) -> str:
    tid = html.escape(task["id"])
    ttype = task["typ"]
    is_bonus = bool(task.get("ist_zusatzaufgabe"))
    bonus_cls = " bonus-task" if is_bonus else ""
    badge_bonus = (
        '<span class="pill pill-bonus">&#11088; Zusatz- / Knobelaufgabe (Bonus)</span>'
        if is_bonus
        else f'<span class="pill">Aufgabe {idx}</span>'
    )

    body_parts: list[str] = []

    if ttype == "multiple_choice":
        opts = task.get("mc_optionen", [])
        multi = sum(1 for o in opts if o.get("ist_korrekt")) > 1
        inp_type = "checkbox" if multi else "radio"
        items = []
        for o_idx, opt in enumerate(opts):
            items.append(
                f'<label class="mc-option">'
                f'<input type="{inp_type}" name="mc-{tid}" value="{o_idx}" class="mc-input" style="margin-top:0.3rem;">'
                f"<div>"
                f'<div><strong>{html.escape(opt.get("buchstabe", ""))}:</strong> {fmt_inline(opt.get("text", ""))}</div>'
                f'<div class="mc-feedback">{fmt_inline(opt.get("feedback", ""))}</div>'
                f"</div>"
                f"</label>"
            )
        body_parts.append(f'<div class="mc-list">{"".join(items)}</div>')

    elif ttype == "lueckentext":
        ld = task.get("lueckentext_daten", {})
        blanks = ld.get("luecken", [])
        words = [b["korrekte_antwort"] for b in blanks] + list(
            ld.get("zusatz_ablenker_woerter", [])
        )
        # Deterministic sort for word bank
        words_sorted = sorted(words, key=lambda w: w.lower())
        chips = "".join(
            f'<button type="button" class="word-chip" data-word="{html.escape(w, quote=True)}">{html.escape(w)}</button>'
            for w in words_sorted
        )
        raw_txt = html.escape(ld.get("text_mit_platzhaltern", ""))
        for b in blanks:
            nr = b["nr"]
            inp_html = (
                f'<input type="text" id="cloze-{tid}-{nr}" class="cloze-input" '
                f'placeholder="({nr}) ..." autocomplete="off">'
            )
            raw_txt = raw_txt.replace("{" + str(nr) + "}", inp_html)
        body_parts.append(
            f'<div class="word-bank"><span style="font-size:0.85rem;color:#475569;width:100%;">Wortspeicher (zum Einfuegen anklicken oder selbst tippen):</span>{chips}</div>'
            f'<div style="line-height:2.2;">{raw_txt}</div>'
        )

    elif ttype == "zuordnung":
        pairs = task.get("zuordnung_paare", [])
        right_options = sorted({p["rechts"] for p in pairs}, key=lambda s: s.lower())
        rows = []
        for p_idx, pair in enumerate(pairs):
            opts_html = ['<option value="">-- Bitte zuordnen --</option>'] + [
                f'<option value="{html.escape(r, quote=True)}">{html.escape(r)}</option>'
                for r in right_options
            ]
            rows.append(
                f'<div class="match-row">'
                f'<div><strong>{fmt_inline(pair["links"])}</strong></div>'
                f'<select id="match-{tid}-{p_idx}" class="match-select">{"".join(opts_html)}</select>'
                f"</div>"
            )
        body_parts.append("".join(rows))

    elif ttype == "reihenfolge":
        body_parts.append(f'<div id="order-list-{tid}"></div>')

    elif ttype == "richtig_falsch":
        rows = []
        for s_idx, stmt in enumerate(task.get("richtig_falsch_aussagen", [])):
            rows.append(
                f'<div class="tf-row">'
                f'<div style="flex:1;min-width:220px;">{s_idx + 1}. {fmt_inline(stmt["aussage"])}</div>'
                f'<div class="tf-btns">'
                f'<button type="button" class="tf-choice" data-task="{tid}" data-idx="{s_idx}" data-val="true">Richtig</button>'
                f'<button type="button" class="tf-choice" data-task="{tid}" data-idx="{s_idx}" data-val="false">Falsch</button>'
                f"</div>"
                f"</div>"
            )
        body_parts.append("".join(rows))

    elif ttype == "freitext":
        fd = task.get("freitext_daten", {})
        criteria = fd.get("selbstcheck_kriterien", [])
        crit_items = "".join(
            f'<label style="display:block;margin:0.35rem 0;cursor:pointer;">'
            f'<input type="checkbox" class="sc-cb-{tid}"> {fmt_inline(c)}</label>'
            for c in criteria
        )
        body_parts.append(
            f'<textarea id="freitext-{tid}" class="freitext-area" placeholder="Schreibe hier deine Loesung / Begruendung..."></textarea>'
            f'<div id="selfcheck-{tid}" class="selfcheck-box">'
            f"<strong>Selbst-Check – erfuellt deine Antwort diese Punkte?</strong>"
            f"{crit_items}"
            f"</div>"
        )

    # Hints (progressive scaffolding)
    hints = task.get("hilfekarten", [])
    hint_btns: list[str] = []
    hint_panels: list[str] = []
    for h_idx, h_text in enumerate(hints):
        btn_id = f"hint-btn-{tid}-{h_idx}"
        panel_id = f"hint-panel-{tid}-{h_idx}"
        unlock_attr = (
            f' data-unlock-next="hint-btn-{tid}-{h_idx + 1}"'
            if h_idx + 1 < len(hints)
            else ""
        )
        hidden_style = ' style="display:none;"' if h_idx > 0 else ""
        hint_btns.append(
            f'<button type="button" id="{btn_id}" class="btn btn-hint" '
            f'data-hint-target="{panel_id}"{unlock_attr}{hidden_style}>'
            f"&#128161; Tipp {h_idx + 1} anzeigen</button>"
        )
        hint_panels.append(
            f'<div id="{panel_id}" class="hint-panel">'
            f"<strong>Tipp {h_idx + 1}:</strong> {fmt_inline(h_text)}</div>"
        )

    check_label = (
        "Mit Musterloesung vergleichen" if ttype == "freitext" else "Antwort pruefen"
    )

    return f"""
    <section id="task-{tid}" class="card task-card{bonus_cls}">
      <div class="task-top">
        <div class="task-meta">
          {badge_bonus}
          <span class="pill">{html.escape(task["anforderungsbereich"].replace("_", " "))}</span>
          <span class="pill">ca. {task["dauer_minuten"]} Min.</span>
        </div>
        <span class="pill pill-points">{task["punkte"]} Punkte</span>
      </div>
      <h3 style="margin:0.2rem 0 0.3rem;">{fmt_inline(task["titel"])}</h3>
      <p class="task-instruction">{fmt_inline(task["aufgabenstellung_interaktiv"])}</p>
      {"".join(body_parts)}
      <div class="task-actions">
        <button type="button" id="check-btn-{tid}" class="btn btn-primary">{check_label}</button>
        {"".join(hint_btns)}
      </div>
      {"".join(hint_panels)}
      <div id="result-{tid}" class="task-result"></div>
    </section>
    """


def build_interactive_files(
    out_dir: Path,
    params: dict[str, Any],
    facts: dict[str, Any],
    didactics: dict[str, Any],
    material: dict[str, Any],
    assessment: dict[str, Any],
) -> list[Path]:
    css = (ASSETS_DIR / "interactive.css").read_text(encoding="utf-8")
    js = (ASSETS_DIR / "interactive.js").read_text(encoding="utf-8")

    glossary = material.get("glossar", [])
    goals_html = "".join(
        f"<li>{fmt_inline(g)}</li>" for g in material.get("lernziele_schueler", [])
    )

    sections_html: list[str] = []
    for sec in material.get("abschnitte", []):
        nr = sec["nr"]
        paras = "".join(
            f"<p>{fmt_inline(p, glossary)}</p>" for p in sec.get("inhalt_absaetze", [])
        )
        vis_html = render_visual(sec.get("visualisierung", {}))
        ex = sec.get("alltagsbeispiel", {})
        kc = sec.get("verstaendnis_kurzcheck", {})
        sections_html.append(
            f"""
            <article class="card">
              <div class="section-header">
                <h2 class="section-title"><span class="section-num">{nr}</span>{fmt_inline(sec["ueberschrift"])}</h2>
                <label class="read-check-label">
                  <input type="checkbox" class="section-read-checkbox" data-section="{nr}">
                  Verstanden
                </label>
              </div>
              {paras}
              {vis_html}
              <div class="merksatz-box">
                <div class="merksatz-title">&#128204; Merksatz</div>
                <div>{fmt_inline(sec.get("merksatz", ""))}</div>
              </div>
              <div class="example-box">
                <strong>Alltagsbeispiel – {fmt_inline(ex.get("titel", ""))}:</strong>
                <div style="margin-top:0.25rem;">{fmt_inline(ex.get("beschreibung", ""))}</div>
              </div>
              <div class="mini-check">
                <strong>Kurz-Check:</strong> {fmt_inline(kc.get("frage", ""))}<br>
                <button type="button" class="btn btn-secondary mini-check-btn" style="margin-top:0.45rem;">Kurze Antwort pruefen</button>
                <div style="display:none;margin-top:0.5rem;padding:0.6rem 0.85rem;background:#ecfdf5;border-radius:8px;border:1px solid #a7f3d0;">
                  <strong>Antwort:</strong> {fmt_inline(kc.get("antwort", ""))}
                </div>
              </div>
            </article>
            """
        )

    tasks_html = "".join(
        render_task_interactive(t, i + 1)
        for i, t in enumerate(assessment.get("aufgaben", []))
    )

    glossary_cards = "".join(
        f'<div class="glossary-item"><strong>{html.escape(g["begriff"])}</strong>'
        f'<div style="margin-top:0.25rem;font-size:0.93rem;">{fmt_inline(g["erklaerung"])}</div></div>'
        for g in glossary
    )
    cheat_items = "".join(
        f"<li>{fmt_inline(c)}</li>"
        for c in material.get("zusammenfassung_spickzettel", [])
    )

    refl_rows = "".join(
        f'<div class="refl-row">'
        f"<span>{fmt_inline(r)}</span>"
        f'<div class="refl-faces">'
        f'<button type="button" class="refl-btn">&#128512; Sicher</button>'
        f'<button type="button" class="refl-btn">&#128578; Geht gut</button>'
        f'<button type="button" class="refl-btn">&#129300; Noch ueben</button>'
        f"</div></div>"
        for r in assessment.get("selbstreflexion_aussagen", [])
    )

    # Embed student-needed JSON safely
    embedded_payload = json.dumps(
        {"material": material, "assessment": assessment}, ensure_ascii=False
    ).replace("</", "<\\/")

    intro = material.get("einstieg", {})
    student_html = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:;">
  <title>{html.escape(material.get("titel", params["thema"]))} – Interaktives Lernmodul</title>
  <style>{css}</style>
</head>
<body>
  <header class="app-header">
    <div class="container">
      <div class="meta-badges">
        <span class="badge">{html.escape(params["fach"])}</span>
        <span class="badge">{params["schuljahr"]}. Klasse &middot; {html.escape(params["schultyp"])}</span>
        <span class="badge">&#9201; ca. {params["lerndauer_minuten"]} Minuten</span>
      </div>
      <h1 class="app-title">{html.escape(material.get("titel", ""))}</h1>
      <p class="app-subtitle">{html.escape(material.get("untertitel", ""))}</p>
      <div class="progress-wrap">
        <div class="progress-track"><div id="progress-fill" class="progress-fill"></div></div>
        <span id="progress-label" class="progress-label">0% bearbeitet</span>
      </div>
    </div>
  </header>

  <nav class="nav-tabs">
    <div class="nav-tabs-inner">
      <button type="button" class="tab-btn active" data-tab="lernen">1. Entdecken &amp; Lernen</button>
      <button type="button" class="tab-btn" data-tab="ueben">2. Ueben &amp; Testen</button>
      <button type="button" class="tab-btn" data-tab="spickzettel">3. Spickzettel &amp; Woerterbuch</button>
      <button type="button" class="tab-btn" data-tab="auswertung">4. Auswertung &amp; Check</button>
    </div>
  </nav>

  <main class="container">
    <div id="panel-lernen" class="tab-panel active">
      <section class="card goals-card">
        <h2 style="margin:0 0 0.3rem;font-size:1.15rem;">&#127919; Deine Lernziele fuer heute</h2>
        <ul class="goals-list">{goals_html}</ul>
      </section>

      <section class="card intro-card">
        <h2 style="margin:0 0 0.5rem;font-size:1.25rem;">{fmt_inline(intro.get("ueberschrift", "Einstieg"))}</h2>
        <p style="margin:0;">{fmt_inline(intro.get("story_oder_problemstellung", ""))}</p>
        <div class="impuls-box">&#128173; Denkanstoss: {fmt_inline(intro.get("impulsfrage", ""))}</div>
      </section>

      {"".join(sections_html)}

      <div class="step-footer-nav">
        <span></span>
        <button type="button" class="btn btn-primary" data-goto-tab="ueben">Weiter zu den Aufgaben &rarr;</button>
      </div>
    </div>

    <div id="panel-ueben" class="tab-panel">
      <section class="card">
        <h2 style="margin:0 0 0.4rem;">&#9997;&#65039; Uebungen &amp; Lernzielkontrolle</h2>
        <p style="margin:0;color:#475569;">{fmt_inline(assessment.get("einleitungstext_aufgaben", ""))}</p>
      </section>
      {tasks_html}
      <div class="step-footer-nav">
        <button type="button" class="btn btn-secondary" data-goto-tab="lernen">&larr; Zurueck zum Lerntext</button>
        <button type="button" class="btn btn-primary" data-goto-tab="auswertung">Zur Gesamtauswertung &rarr;</button>
      </div>
    </div>

    <div id="panel-spickzettel" class="tab-panel">
      <section class="card">
        <h2 style="margin:0 0 0.65rem;">&#128221; Kompakt-Spickzettel (Das Wichtigste in Kuerze)</h2>
        <ul class="goals-list">{cheat_items}</ul>
      </section>
      <section class="card">
        <h2 style="margin:0 0 0.85rem;">&#128214; Wortspeicher / Glossar</h2>
        <div class="glossary-grid">{glossary_cards}</div>
      </section>
    </div>

    <div id="panel-auswertung" class="tab-panel">
      <section class="card score-hero">
        <div style="font-size:0.9rem;text-transform:uppercase;color:#475569;font-weight:700;">Dein aktueller Punktestand</div>
        <div id="final-score-num" class="score-big">0 / {assessment["gesamt_punkte"]} P.</div>
        <p id="final-score-msg" style="max-width:600px;margin:0.6rem auto 1.1rem;"></p>
        <button type="button" class="btn btn-secondary" onclick="window.print()">&#128424; Seite drucken / speichern</button>
      </section>

      <section class="card">
        <h2 style="margin:0 0 0.65rem;">&#129504; Selbsteinschaetzung: Wie sicher fuehlst du dich?</h2>
        {refl_rows}
      </section>
    </div>
  </main>

  <script>const DATA = {embedded_payload};</script>
  <script>{js}</script>
</body>
</html>
"""

    student_path = out_dir / "interaktiv_schueler.html"
    student_path.write_text(student_html, encoding="utf-8")

    # Also build concise interactive teacher companion sheet
    lz_rows = "".join(
        f"<tr><td><strong>{html.escape(lz['id'])}</strong></td>"
        f"<td>{html.escape(lz['anforderungsbereich'])}</td>"
        f"<td>{html.escape(lz['operator'])}</td>"
        f"<td>{html.escape(lz['zielformulierung_lehrer'])}</td></tr>"
        for lz in didactics.get("lernziele", [])
    )
    sol_cards = "".join(
        f'<div class="card"><h3 style="margin-top:0;">{html.escape(t["id"])}: {html.escape(t["titel"])} '
        f'({t["punkte"]} P., {html.escape(t["lernziel_ref"])}, {html.escape(t["anforderungsbereich"])})</h3>'
        f'<p><strong>Kurzloesung:</strong> {fmt_inline(t["loesung"]["kurzloesung_schueler"])}</p>'
        f'<p><strong>Erwartungshorizont:</strong> {fmt_inline(t["loesung"]["erwartungshorizont_lehrer"])}</p>'
        f'<p><strong>Punkteverteilung:</strong> {fmt_inline(t["loesung"]["punkteverteilung"])}</p>'
        f'<p style="color:#92400e;margin-bottom:0;"><strong>Typischer Stolperstein:</strong> {fmt_inline(t["loesung"]["typischer_stolperstein"])}</p></div>'
        for t in assessment.get("aufgaben", [])
    )
    zb = didactics.get("zeit_und_mengenbudget", {})
    red = didactics.get("didaktische_reduktion", {})
    omitted = ", ".join(red.get("bewusst_weggelassen", []))
    lh = assessment.get("lehrer_didaktik_hinweise", {})

    teacher_html = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:;">
  <title>Lehrer-Begleitblatt (Interaktiv) – {html.escape(material.get("titel", ""))}</title>
  <style>{css}</style>
</head>
<body>
  <header class="app-header" style="background:linear-gradient(135deg,#0f172a,#334155);">
    <div class="container">
      <div class="meta-badges">
        <span class="badge">Lehrkraft-Begleitdokument</span>
        <span class="badge">{html.escape(params["fach"])} &middot; Kl. {params["schuljahr"]} ({html.escape(params["schultyp"])})</span>
        <span class="badge">{html.escape(params.get("bundesland", "DACH"))}</span>
      </div>
      <h1 class="app-title">{html.escape(material.get("titel", ""))}</h1>
      <p class="app-subtitle">Didaktischer Kommentar, Zeitbudget &amp; Erwartungshorizont zum interaktiven Modul</p>
    </div>
  </header>
  <main class="container">
    <section class="card">
      <h2 style="margin-top:0;">1. Zeitplanung ({zb.get("gesamt_minuten")} Min.) &amp; Didaktische Reduktion</h2>
      <p><strong>Aufteilung:</strong> Einstieg {zb.get("einstieg_minuten")} Min. &middot; Erarbeitung {zb.get("erarbeitung_minuten")} Min. &middot; Uebung/Test {zb.get("uebung_und_test_minuten")} Min. &middot; Reflexion {zb.get("sicherung_reflexion_minuten")} Min.</p>
      <p><strong>Begruendung:</strong> {fmt_inline(zb.get("begruendung_zeitrechnung", ""))}</p>
      <p><strong>Bewusst weggelassen (Didaktische Reduktion):</strong> {html.escape(omitted)}</p>
      <p><strong>Einsatzhinweise:</strong> {fmt_inline(lh.get("unterrichtseinsatz", ""))}</p>
      <p><strong>Differenzierung:</strong> {fmt_inline(lh.get("differenzierung_tipps", ""))}</p>
    </section>
    <section class="card">
      <h2 style="margin-top:0;">2. Lernziele (Constructive Alignment)</h2>
      <table class="comp-table">
        <thead><tr><th>ID</th><th>AFB</th><th>Operator</th><th>Kompetenzziel</th></tr></thead>
        <tbody>{lz_rows}</tbody>
      </table>
    </section>
    <h2 style="margin:1.5rem 0 0.75rem;">3. Musterloesungen &amp; Erwartungshorizont</h2>
    {sol_cards}
  </main>
</body>
</html>
"""
    teacher_path = out_dir / "interaktiv_lehrer_uebersicht.html"
    teacher_path.write_text(teacher_html, encoding="utf-8")

    return [student_path, teacher_path]
