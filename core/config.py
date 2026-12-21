"""Configuration loader/saver for portable LernApp (defaults to local llama.cpp on port 8080)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config.json"

DEFAULT_ALLOWED_DOMAINS = [
    # Enzyklopaedien & Kinder-/Schuelerwissen
    "de.wikipedia.org",
    "klexikon.zum.de",
    "hanisauland.de",
    "kindernetz.de",
    "wdrmaus.de",
    "fragfinn.de",
    "helles-koepfchen.de",
    "geolino.de",
    # Oeffentlich-rechtliche & freie Bildungsplattformen
    "planet-wissen.de",
    "planet-schule.de",
    "serlo.org",
    "bpb.de",
    # MINT, Natur, Geschichte & Sprache
    "leifiphysik.de",
    "leifichemie.de",
    "weltderphysik.de",
    "chemie.de",
    "spektrum.de",
    "nabu.de",
    "bund.net",
    "dwd.de",
    "dlr.de",
    "dhm.de",
    "duden.de",
    "dwds.de",
    # Offizielle Lehrplaene & Bildungsserver (DACH)
    "bildungsserver.de",
    "lehrplanplus.bayern.de",
    "schulentwicklung.nrw.de",
    "bildungsplaene-bw.de",
    "schule-bw.de",
    "bildungsserver.berlin-brandenburg.de",
    "bildung-rp.de",
    "bildungsserver.hessen.de",
    "nibis.de",
    "bmbwf.gv.at",
    "lehrplan.ch",
]

DEFAULT_CONFIG: dict[str, Any] = {
    "llm_base_url": "http://localhost:8080/v1",
    "llm_model": "",
    "llm_api_key": "",
    "temperature": 0.35,
    "max_tokens": 12288,
    "timeout_seconds": 360,
    "max_revisions": 2,
    "web_search_mode": "aus",
    "allowed_domains": list(DEFAULT_ALLOWED_DOMAINS),
    "server_host": "127.0.0.1",
    "server_port": 8766,
}


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except (OSError, json.JSONDecodeError):
            pass
    if not isinstance(cfg.get("allowed_domains"), list):
        cfg["allowed_domains"] = list(DEFAULT_ALLOWED_DOMAINS)
    return cfg


def save_config(updates: dict[str, Any], path: Path = CONFIG_PATH) -> dict[str, Any]:
    cfg = load_config(path)
    for key in DEFAULT_CONFIG:
        if key in updates:
            cfg[key] = updates[key]
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg
