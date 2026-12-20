"""Builds DIN-A4 print-ready HTML files (student worksheet, foldable hint sheet, teacher answer book)."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from renderer.render_interactive import ASSETS_DIR, fmt_inline, render_visual
from renderer.svg_sanitizer import sanitize_svg


def render_print_visual(vis: dict[str, Any]) -> str:
    vtype = vis.get("typ", "keine")
    if vtype == "keine":
        return ""
    title = (
        f'<div style="font-weight:700;margin-bottom:1.5mm;">{html.escape(vis.get("titel", ""))}</div>'
        if vis.get("titel")
        else ""
    )
    cap = (
        f'<div style="font-size:8.5pt;color:#334155;margin-top:1.5mm;">{html.escape(vis.get("bildunterschrift", ""))}</div>'
        if vis.get("bildunterschrift")
        else ""
    )

    if vtype == "svg" and vis.get("svg_code", "").strip():
        safe_svg = sanitize_svg(vis["svg_code"])
        if safe_svg:
            return f'<div class="print-visual">{title}{safe_svg}{cap}</div>'
        return ""
    if vtype == "schaubild_schritte" and vis.get("schritte"):
        rows = "".join(
            f"<tr><td style='width:9mm;font-weight:700;'>{i}.</td>"
            f"<td><strong>{fmt_inline(s.get('schritt_titel', ''))}:</strong> {fmt_inline(s.get('beschreibung', ''))}</td></tr>"
            for i, s in enumerate(vis["schritte"], start=1)
        )
        return f'<div class="print-visual">{title}<table class="print-table"><tbody>{rows}</tbody></table>{cap}</div>'
    if vtype == "vergleichstabelle" and vis.get("tabelle_spalten"):
        ths = "".join(f"<th>{fmt_inline(c)}</th>" for c in vis["tabelle_spalten"])
        trs = "".join(
            "<tr>" + "".join(f"<td>{fmt_inline(cell)}</td>" for cell in row) + "</tr>"
            for row in vis.get("tabelle_zeilen", [])
        )
        return f'<div class="print-visual">{title}<table class="print-table"><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>{cap}</div>'
    return render_visual(vis)


def render_print_task(task: dict[str, Any], idx: int, schuljahr: int) -> str:
    ttype = task["typ"]
    is_bonus = bool(task.get("ist_zusatzaufgabe"))
    prefix = "&#9733; Zusatzaufgabe" if is_bonus else f"Aufgabe {idx}"
    pts_label = (
        f"Bonus: ___ / {task['punkte']} P."
        if is_bonus
        else f"___ / {task['punkte']} P."
    )

    body = ""
    if ttype == "multiple_choice":
        rows = "".join(
            f'<div class="mc-print-row"><span class="checkbox-square"></span>'
            f'<strong>{html.escape(o["buchstabe"])})</strong> {fmt_inline(o["text"])}</div>'
            for o in task.get("mc_optionen", [])
        )
        body = rows

    elif ttype == "lueckentext":
        ld = task.get("lueckentext_daten", {})
        blanks = ld.get("luecken", [])
        words = sorted(
            [b["korrekte_antwort"] for b in blanks]
            + list(ld.get("zusatz_ablenker_woerter", [])),
            key=lambda w: w.lower(),
        )
        wb_str = " &bull; ".join(html.escape(w) for w in words)
        txt = html.escape(ld.get("text_mit_platzhaltern", ""))
        for b in blanks:
            nr = b["nr"]
            txt = txt.replace(
                "{" + str(nr) + "}",
                f'<span class="blank-line">({nr})</span>',
            )
        body = (
            f'<div class="wordbank-print"><strong>Wortspeicher:</strong> {wb_str}</div>'
            f'<div style="line-height:2.1;">{txt}</div>'
        )

    elif ttype == "zuordnung":
        pairs = task.get("zuordnung_paare", [])
        shuffled_right = sorted([p["rechts"] for p in pairs], key=lambda s: s.lower())
        letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        rows = []
        for i, pair in enumerate(pairs):
            right_txt = shuffled_right[i] if i < len(shuffled_right) else ""
            letter = letters[i] if i < len(letters) else str(i + 1)
            rows.append(
                f"<tr>"
                f"<td style='width:44%;'><strong>{i + 1}.</strong> {fmt_inline(pair['links'])}</td>"
                f"<td style='width:12%;text-align:center;'><strong>{i + 1} &rarr; [ ___ ]</strong></td>"
                f"<td style='width:44%;'><strong>{letter})</strong> {fmt_inline(right_txt)}</td>"
                f"</tr>"
            )
        body = f'<table class="print-table"><thead><tr><th>Begriff / Ausgangspunkt</th><th>Loesung</th><th>Passende Zuordnung</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'

    elif ttype == "reihenfolge":
        elems = list(task.get("reihenfolge_elemente", []))
        # Deterministic permutation
        shuffled = sorted(elems, key=lambda s: (len(s) % 5, s.lower()))
        if shuffled == elems and len(shuffled) > 1:
            shuffled[0], shuffled[1] = shuffled[1], shuffled[0]
        rows = "".join(
            f'<div class="mc-print-row"><strong>[ ___ ]</strong> &nbsp;{fmt_inline(el)}</div>'
            for el in shuffled
        )
        body = rows

    elif ttype == "richtig_falsch":
        rows = "".join(
            f"<tr><td>{i + 1}. {fmt_inline(s['aussage'])}</td>"
            f"<td style='width:18mm;text-align:center;'><span class='checkbox-square'></span></td>"
            f"<td style='width:18mm;text-align:center;'><span class='checkbox-square'></span></td></tr>"
            for i, s in enumerate(task.get("richtig_falsch_aussagen", []))
        )
        body = f'<table class="print-table"><thead><tr><th>Aussage</th><th>Richtig</th><th>Falsch</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'

    elif ttype == "freitext":
        fd = task.get("freitext_daten", {})
        stype = fd.get("schreibfeld_typ", "linien")
        lines = max(3, int(fd.get("druck_zeilen_anzahl", 5)))
        line_h_mm = 10.5 if schuljahr <= 3 else 8.5
        if stype == "karo":
            height_mm = max(25, lines * 8)
            body = f'<div class="karo-grid" style="height:{height_mm}mm;"></div>'
        elif stype == "blanko":
            height_mm = max(25, lines * 8)
            body = f'<div class="blanko-box" style="height:{height_mm}mm;"></div>'
        else:
            line_divs = "".join(
                f'<div class="writing-line-row" style="height:{line_h_mm}mm;"></div>'
                for _ in range(lines)
            )
            body = f'<div class="writing-lines">{line_divs}</div>'

    return f"""
    <div class="print-task">
      <div class="print-task-head">
        <div><strong>{prefix}: {fmt_inline(task["titel"])}</strong>
        <span style="font-size:8.5pt;color:#475569;">({html.escape(task["anforderungsbereich"].replace("_", " "))})</span></div>
        <div class="pts-box">{pts_label}</div>
      </div>
      <p style="margin-bottom:2mm;">{fmt_inline(task["aufgabenstellung_druck"])}</p>
      {body}
    </div>
    """


def build_printable_files(
    out_dir: Path,
    params: dict[str, Any],
    facts: dict[str, Any],
    didactics: dict[str, Any],
    material: dict[str, Any],
    assessment: dict[str, Any],
) -> list[Path]:
    css = (ASSETS_DIR / "printable_a4.css").read_text(encoding="utf-8")
    written: list[Path] = []

    goals_li = "".join(
        f"<li>{fmt_inline(g)}</li>" for g in material.get("lernziele_schueler", [])
    )
    intro = material.get("einstieg", {})

    sec_blocks: list[str] = []
    for sec in material.get("abschnitte", []):
        paras = "".join(f"<p>{fmt_inline(p)}</p>" for p in sec.get("inhalt_absaetze", []))
        vis = render_print_visual(sec.get("visualisierung", {}))
        ex = sec.get("alltagsbeispiel", {})
        sec_blocks.append(
            f"""
            <section>
              <h2 class="sec-heading">{sec["nr"]}. {fmt_inline(sec["ueberschrift"])}</h2>
              {paras}
              {vis}
              <div class="box box-merksatz">
                <strong>Merksatz:</strong> {fmt_inline(sec.get("merksatz", ""))}
              </div>
              <div class="box box-gray">
                <strong>Beispiel ({fmt_inline(ex.get("titel", ""))}):</strong> {fmt_inline(ex.get("beschreibung", ""))}
              </div>
            </section>
            """
        )

    glossary_items = " &bull; ".join(
        f"<strong>{html.escape(g['begriff'])}:</strong> {fmt_inline(g['erklaerung'])}"
        for g in material.get("glossar", [])
    )

    tasks_blocks = "".join(
        render_print_task(t, i + 1, int(params["schuljahr"]))
        for i, t in enumerate(assessment.get("aufgaben", []))
    )

    refl_rows = "".join(
        f"<tr><td>{fmt_inline(r)}</td>"
        f"<td style='width:22mm;text-align:center;'><span class='checkbox-square'></span> Sicher</td>"
        f"<td style='width:24mm;text-align:center;'><span class='checkbox-square'></span> Geht gut</td>"
        f"<td style='width:26mm;text-align:center;'><span class='checkbox-square'></span> Noch ueben</td></tr>"
        for r in assessment.get("selbstreflexion_aussagen", [])
    )

    student_ws_html = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:;">
  <title>Arbeitsblatt – {html.escape(material.get("titel", ""))}</title>
  <style>{css}</style>
</head>
<body>
  <div class="screen-toolbar">
    <span>Druckvorschau (DIN A4) – Schueler-Arbeitsblatt</span>
    <button type="button" onclick="window.print()">Drucken / Als PDF speichern</button>
  </div>
  <div class="sheet">
    <table class="ws-header">
      <tr>
        <td style="width:38%;"><strong>Name:</strong> ___________________________</td>
        <td style="width:24%;"><strong>Klasse:</strong> {params["schuljahr"]} ({html.escape(params["schultyp"])})</td>
        <td style="width:18%;"><strong>Fach:</strong> {html.escape(params["fach"])}</td>
        <td style="width:20%;"><strong>Zeit:</strong> {params["lerndauer_minuten"]} Min.</td>
      </tr>
    </table>

    <div class="ws-title-block">
      <h1 class="ws-title">{html.escape(material.get("titel", ""))}</h1>
      <p class="ws-subtitle">{html.escape(material.get("untertitel", ""))}</p>
    </div>

    <div class="box box-gray">
      <strong>Deine Lernziele:</strong>
      <ul style="margin:1mm 0 0;padding-left:5mm;">{goals_li}</ul>
    </div>

    <div class="box">
      <strong>{fmt_inline(intro.get("ueberschrift", "Einstieg"))}:</strong>
      {fmt_inline(intro.get("story_oder_problemstellung", ""))}
      <div style="margin-top:1.5mm;font-style:italic;"><strong>Denkfrage:</strong> {fmt_inline(intro.get("impulsfrage", ""))}</div>
    </div>

    {"".join(sec_blocks)}

    <div class="box box-gray">
      <strong>Wortspeicher / Wichtige Begriffe:</strong><br>
      <span style="font-size:9.5pt;">{glossary_items}</span>
    </div>

    <div class="page-break"></div>
    <h2 class="sec-heading" style="font-size:14pt;border-bottom-width:1.5pt;">Uebungen &amp; Lernzielkontrolle (Gesamt: ___ / {assessment["gesamt_punkte"]} Punkte)</h2>
    <p>{fmt_inline(assessment.get("einleitungstext_aufgaben", ""))}</p>

    {tasks_blocks}

    <div class="box" style="margin-top:5mm;">
      <strong>Selbsteinschaetzung zum Abschluss:</strong>
      <table class="print-table" style="margin-top:2mm;"><tbody>{refl_rows}</tbody></table>
    </div>
  </div>
</body>
</html>
"""
    ws_path = out_dir / "druck_arbeitsblatt_schueler.html"
    ws_path.write_text(student_ws_html, encoding="utf-8")
    written.append(ws_path)

    # 2. Separate foldable / desk Hint Cards sheet (no spoilers on worksheet!)
    hint_cards: list[str] = []
    for idx, t in enumerate(assessment.get("aufgaben", []), start=1):
        for h_i, h_txt in enumerate(t.get("hilfekarten", []), start=1):
            hint_cards.append(
                f'<div class="hint-cut-card">'
                f'<div style="font-size:8.5pt;color:#475569;text-transform:uppercase;font-weight:700;">'
                f'&#9986; Hilfekarte &middot; Aufgabe {idx} ({html.escape(t["id"])}) &middot; Tipp {h_i}</div>'
                f'<div style="font-weight:700;margin:1mm 0;">{fmt_inline(t["titel"])}</div>'
                f"<div>{fmt_inline(h_txt)}</div>"
                f"</div>"
            )

    if hint_cards:
        hints_html = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:;">
  <title>Hilfekarten – {html.escape(material.get("titel", ""))}</title>
  <style>{css}</style>
</head>
<body>
  <div class="screen-toolbar">
    <span>Druckvorschau (DIN A4) – Gestufte Hilfekarten (Scaffolding)</span>
    <button type="button" onclick="window.print()">Drucken / Als PDF speichern</button>
  </div>
  <div class="sheet">
    <div class="ws-title-block">
      <h1 class="ws-title">Gestufte Hilfekarten: {html.escape(material.get("titel", ""))}</h1>
      <p class="ws-subtitle">Hinweis fuer Lehrkraefte: Karten entlang der gestrichelten Linie ausschneiden und an der Hilfestation / am Pult verdeckt auslegen.</p>
    </div>
    <div class="hint-card-grid">
      {"".join(hint_cards)}
    </div>
  </div>
</body>
</html>
"""
        hints_path = out_dir / "druck_hilfekarten.html"
        hints_path.write_text(hints_html, encoding="utf-8")
        written.append(hints_path)

    # 3. Separate Teacher Solution & Rubric Sheet
    zb = didactics.get("zeit_und_mengenbudget", {})
    red = didactics.get("didaktische_reduktion", {})
    lh = assessment.get("lehrer_didaktik_hinweise", {})

    lz_rows = "".join(
        f"<tr><td><strong>{html.escape(lz['id'])}</strong></td>"
        f"<td>{html.escape(lz['anforderungsbereich'])}</td>"
        f"<td>{html.escape(lz['operator'])}</td>"
        f"<td>{html.escape(lz['zielformulierung_lehrer'])}</td></tr>"
        for lz in didactics.get("lernziele", [])
    )

    misconceptions_li = "".join(
        f"<li><strong>{fmt_inline(m['fehlvorstellung'])}:</strong> {fmt_inline(m['wie_korrigieren'])}</li>"
        for m in facts.get("typische_fehlvorstellungen", [])
    )

    sol_blocks = "".join(
        f"""
        <div class="box">
          <div style="display:flex;justify-content:space-between;">
            <strong>Aufgabe {i + 1} ({html.escape(t["id"])}): {fmt_inline(t["titel"])}{" [Zusatzaufgabe]" if t.get("ist_zusatzaufgabe") else ""}</strong>
            <strong>{t["punkte"]} P. ({html.escape(t["lernziel_ref"])} / {html.escape(t["anforderungsbereich"])})</strong>
          </div>
          <p style="margin-top:1.5mm;"><strong>Musterloesung:</strong> {fmt_inline(t["loesung"]["kurzloesung_schueler"])}</p>
          <p><strong>Erwartungshorizont:</strong> {fmt_inline(t["loesung"]["erwartungshorizont_lehrer"])}</p>
          <p><strong>Punktevergabe:</strong> {fmt_inline(t["loesung"]["punkteverteilung"])}</p>
          <p style="margin-bottom:0;color:#334155;"><em>Typischer Schuelerfehler: {fmt_inline(t["loesung"]["typischer_stolperstein"])}</em></p>
        </div>
        """
        for i, t in enumerate(assessment.get("aufgaben", []))
    )

    key_rows = "".join(
        f"<tr><td><strong>{html.escape(k['stufe'])}</strong></td><td>ab {k['ab_prozent']} %</td><td>{fmt_inline(k['rueckmeldung'])}</td></tr>"
        for k in assessment.get("bewertungsschluessel", [])
    )

    quellen = facts.get("quellen", [])
    quellen_block = ""
    if quellen:
        q_items = "".join(
            f"<li><strong>{html.escape(q.get('titel', ''))}</strong>: <code>{html.escape(q.get('url', ''))}</code></li>"
            for q in quellen
            if q.get("url")
        )
        if q_items:
            quellen_block = (
                '<h2 class="sec-heading">5. Genutzte Fachquellen</h2>'
                f'<ul style="margin:1.5mm 0 3mm;padding-left:5mm;font-size:9pt;">{q_items}</ul>'
            )

    teacher_print_html = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:;">
  <title>Lehrer-Loesungsheft – {html.escape(material.get("titel", ""))}</title>
  <style>{css}</style>
</head>
<body>
  <div class="screen-toolbar">
    <span>Druckvorschau (DIN A4) – Lehrer-Loesungsheft &amp; Erwartungshorizont</span>
    <button type="button" onclick="window.print()">Drucken / Als PDF speichern</button>
  </div>
  <div class="sheet">
    <div class="ws-title-block">
      <h1 class="ws-title">Loesungsheft &amp; Erwartungshorizont (Lehrkraft)</h1>
      <p class="ws-subtitle">{html.escape(material.get("titel", ""))} &middot; {html.escape(params["fach"])}, Klasse {params["schuljahr"]} ({html.escape(params["schultyp"])}) &middot; {html.escape(params.get("bundesland", "DACH"))}</p>
    </div>

    <div class="box box-gray">
      <strong>Zeitplanung ({zb.get("gesamt_minuten")} Min. Gesamt):</strong>
      Einstieg {zb.get("einstieg_minuten")} Min. | Erarbeitung {zb.get("erarbeitung_minuten")} Min. | Uebung/Test {zb.get("uebung_und_test_minuten")} Min. | Reflexion {zb.get("sicherung_reflexion_minuten")} Min.<br>
      <strong>Didaktische Reduktion (bewusst weggelassen):</strong> {html.escape(", ".join(red.get("bewusst_weggelassen", [])))}<br>
      <strong>Unterrichtseinsatz:</strong> {fmt_inline(lh.get("unterrichtseinsatz", ""))}<br>
      <strong>Differenzierung:</strong> {fmt_inline(lh.get("differenzierung_tipps", ""))}
    </div>

    <h2 class="sec-heading">1. Lernziele &amp; Anforderungsbereiche</h2>
    <table class="print-table">
      <thead><tr><th>ID</th><th>AFB</th><th>Operator</th><th>Kompetenzbeschreibung</th></tr></thead>
      <tbody>{lz_rows}</tbody>
    </table>

    <h2 class="sec-heading">2. Typische Schueler-Fehlvorstellungen zum Thema</h2>
    <ul style="margin:1.5mm 0 3mm;padding-left:5mm;">{misconceptions_li}</ul>

    <h2 class="sec-heading">3. Musterloesungen &amp; Punkteverteilung (Pflichtteil: {assessment["gesamt_punkte"]} P.)</h2>
    {sol_blocks}

    <h2 class="sec-heading">4. Bewertungsschluessel</h2>
    <table class="print-table">
      <thead><tr><th>Stufe / Note</th><th>Schwellenwert</th><th>Rueckmeldung</th></tr></thead>
      <tbody>{key_rows}</tbody>
    </table>
    {quellen_block}
  </div>
</body>
</html>
"""
    teacher_path = out_dir / "druck_lehrer_loesungsheft.html"
    teacher_path.write_text(teacher_print_html, encoding="utf-8")
    written.append(teacher_path)

    return written
