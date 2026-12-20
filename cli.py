"""Command-line entrypoint for generating LernApp packages via local llama.cpp."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.config import load_config
from core.pipeline import run_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Erstellt Lernmaterialien ueber die 6-Phasen-Pipeline mit lokalem llama.cpp."
    )
    parser.add_argument("--thema", required=True, help="Lernthema")
    parser.add_argument("--fach", required=True, help="Unterrichtsfach")
    parser.add_argument("--schuljahr", type=int, required=True, help="Klassenstufe (1-13)")
    parser.add_argument("--schultyp", required=True, help="Schulform (z. B. Grundschule, Gymnasium)")
    parser.add_argument("--dauer", type=int, default=45, help="Lerndauer in Minuten")
    parser.add_argument(
        "--modus",
        choices=["interaktiv", "druckfaehig", "beides"],
        default="druckfaehig",
        help="Ausgabe-Modus",
    )
    parser.add_argument("--kontext", default="Alltagsnah und altersgerecht")
    parser.add_argument("--vorwissen", default="Lehrplanuebliches Vorwissen der vorherigen Klassenstufe")
    parser.add_argument("--ausschluesse", default="", help="Was bewusst weggelassen werden soll")
    parser.add_argument("--bundesland", default="Allgemein (DACH)")
    parser.add_argument("--differenzierung", choices=["standard", "dreistufig"], default="dreistufig")
    parser.add_argument("--sprachniveau", choices=["regulaer", "sprachsensibel_daz"], default="regulaer")
    parser.add_argument(
        "--einsatzszenario",
        choices=["selbstlernen", "unterricht_einzelarbeit", "partner_gruppenarbeit", "pruefungsvorbereitung"],
        default="selbstlernen",
    )
    parser.add_argument("--web-recherche", choices=["aus", "allowlist", "offen"], default="aus")
    parser.add_argument("--neu", action="store_true", help="Vorhandene Checkpoints ignorieren")
    parser.add_argument("--no-pdf", action="store_true", help="PDF-Export ueberspringen")
    args = parser.parse_args()

    params = {
        "thema": args.thema,
        "fach": args.fach,
        "schuljahr": args.schuljahr,
        "schultyp": args.schultyp,
        "lerndauer_minuten": args.dauer,
        "ausgabe_modus": args.modus,
        "kontext": args.kontext,
        "vorwissen": args.vorwissen,
        "ausschluesse": args.ausschluesse,
        "bundesland": args.bundesland,
        "differenzierung": args.differenzierung,
        "sprachniveau": args.sprachniveau,
        "einsatzszenario": args.einsatzszenario,
        "web_recherche": args.web_recherche,
        "neu_generieren": args.neu,
    }

    def on_event(ev: dict) -> None:
        print(f"[{ev['progress']:3d}%] {ev['phase']}: {ev['message']}", flush=True)

    result = run_pipeline(
        raw_params=params,
        config=load_config(),
        on_event=on_event,
        try_pdf=not args.no_pdf,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
