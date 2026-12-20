"""Zero-dependency JSON Schema & domain invariant validator for Lernmaterial packages."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMAS_DIR = Path(__file__).resolve().parent

CLICK_WORDS_FORBIDDEN_IN_PRINT = re.compile(
    r"\b(klick\w*|anklick\w*|drag|drop|zieh\w*\s+mit\s+der\s+maus|button|dropdown|tipp-button|aufklapp\w*)\b",
    re.IGNORECASE,
)


def load_schema(name: str) -> dict[str, Any]:
    path = SCHEMAS_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_input_params(raw: dict[str, Any]) -> dict[str, Any]:
    """Fill optional defaults from input_params.schema.json and validate required fields."""
    schema = load_schema("input_params.schema.json")
    params = dict(raw)
    for prop_name, prop_spec in schema.get("properties", {}).items():
        if prop_name not in params and "default" in prop_spec:
            params[prop_name] = prop_spec["default"]
    errors = validate_against_schema(params, schema, path="input_params")
    if errors:
        raise ValueError("Ungueltige Eingabeparameter:\n- " + "\n- ".join(errors))
    return params


def validate_against_schema(
    instance: Any, schema: dict[str, Any], path: str = "$"
) -> list[str]:
    """Lightweight draft-07 subset validator using only Python's standard library."""
    errors: list[str] = []
    expected_type = schema.get("type")

    if expected_type == "object":
        if not isinstance(instance, dict):
            return [f"{path}: erwartet Objekt, erhalten {type(instance).__name__}"]
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: Pflichtfeld '{req}' fehlt")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: unerlaubtes Zusatzfeld '{key}'")
        for key, val in instance.items():
            if key in props:
                errors.extend(validate_against_schema(val, props[key], f"{path}.{key}"))

    elif expected_type == "array":
        if not isinstance(instance, list):
            return [f"{path}: erwartet Liste, erhalten {type(instance).__name__}"]
        min_items = schema.get("minItems")
        max_items = schema.get("maxItems")
        if min_items is not None and len(instance) < min_items:
            errors.append(f"{path}: mindestens {min_items} Eintraege erforderlich (hat {len(instance)})")
        if max_items is not None and len(instance) > max_items:
            errors.append(f"{path}: maximal {max_items} Eintraege erlaubt (hat {len(instance)})")
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(instance):
                errors.extend(validate_against_schema(item, item_schema, f"{path}[{idx}]"))

    elif expected_type == "string":
        if not isinstance(instance, str):
            return [f"{path}: erwartet String, erhalten {type(instance).__name__}"]
        min_len = schema.get("minLength")
        if min_len is not None and len(instance.strip()) < min_len:
            errors.append(f"{path}: Text zu kurz (minLength={min_len})")
        if "enum" in schema and instance not in schema["enum"]:
            errors.append(f"{path}: Wert '{instance}' nicht in {schema['enum']}")

    elif expected_type == "integer":
        if isinstance(instance, bool) or not isinstance(instance, int):
            return [f"{path}: erwartet Ganzzahl, erhalten {type(instance).__name__}"]
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: Wert {instance} kleiner als Minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: Wert {instance} groesser als Maximum {schema['maximum']}")

    elif expected_type == "number":
        if isinstance(instance, bool) or not isinstance(instance, (int, float)):
            return [f"{path}: erwartet Zahl, erhalten {type(instance).__name__}"]
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: Wert {instance} kleiner als Minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: Wert {instance} groesser als Maximum {schema['maximum']}")

    elif expected_type == "boolean":
        if not isinstance(instance, bool):
            return [f"{path}: erwartet Boolean, erhalten {type(instance).__name__}"]

    return errors


def count_material_words(material: dict[str, Any]) -> int:
    """Count total student-facing reading words in material.json."""
    chunks: list[str] = [
        material.get("einstieg", {}).get("story_oder_problemstellung", ""),
        material.get("einstieg", {}).get("impulsfrage", ""),
    ]
    for sec in material.get("abschnitte", []):
        chunks.extend(sec.get("inhalt_absaetze", []))
        chunks.append(sec.get("merksatz", ""))
        chunks.append(sec.get("alltagsbeispiel", {}).get("beschreibung", ""))
    return sum(len(c.split()) for c in chunks if c)


def check_domain_invariants(
    params: dict[str, Any],
    didactics: dict[str, Any],
    material: dict[str, Any],
    assessment: dict[str, Any],
) -> list[str]:
    """Deterministic pedagogical & format checks complementing the LLM validators."""
    issues: list[str] = []

    # 1. Word budget check (allow 25% tolerance before flagging)
    max_words = didactics.get("zeit_und_mengenbudget", {}).get("max_woerter_lerntext_gesamt", 0)
    actual_words = count_material_words(material)
    if max_words > 0 and actual_words > int(max_words * 1.25):
        issues.append(
            f"Wortbudget ueberschritten: Lerntext hat {actual_words} Woerter, erlaubt sind max. {max_words} (inkl. Toleranz {int(max_words * 1.25)})."
        )

    # 2. Print instruction hygiene check
    if params.get("ausgabe_modus") in ("druckfaehig", "beides"):
        for task in assessment.get("aufgaben", []):
            print_instr = task.get("aufgabenstellung_druck", "")
            match = CLICK_WORDS_FORBIDDEN_IN_PRINT.search(print_instr)
            if match:
                issues.append(
                    f"Aufgabe {task.get('id')}: 'aufgabenstellung_druck' enthaelt digitalen Begriff '{match.group(0)}'."
                )

    # 3. Task-type payload completeness
    core_points = 0
    has_bonus = False
    for task in assessment.get("aufgaben", []):
        tid = task.get("id", "?")
        ttype = task.get("typ")
        if not task.get("ist_zusatzaufgabe", False):
            core_points += int(task.get("punkte", 0))
        else:
            has_bonus = True

        if ttype == "multiple_choice":
            opts = task.get("mc_optionen", [])
            if len(opts) < 3:
                issues.append(f"Aufgabe {tid} (multiple_choice): mindestens 3 Antwortoptionen benoetigt.")
            if not any(o.get("ist_korrekt") for o in opts):
                issues.append(f"Aufgabe {tid} (multiple_choice): keine Option als korrekt markiert.")
        elif ttype == "lueckentext":
            ld = task.get("lueckentext_daten", {})
            txt = ld.get("text_mit_platzhaltern", "")
            blanks = ld.get("luecken", [])
            if not blanks:
                issues.append(f"Aufgabe {tid} (lueckentext): 'luecken' ist leer.")
            for b in blanks:
                ph = "{" + str(b.get("nr")) + "}"
                if ph not in txt:
                    issues.append(f"Aufgabe {tid} (lueckentext): Platzhalter {ph} fehlt im Text.")
        elif ttype == "zuordnung":
            if len(task.get("zuordnung_paare", [])) < 3:
                issues.append(f"Aufgabe {tid} (zuordnung): mindestens 3 Zuordnungspaare benoetigt.")
        elif ttype == "reihenfolge":
            if len(task.get("reihenfolge_elemente", [])) < 3:
                issues.append(f"Aufgabe {tid} (reihenfolge): mindestens 3 Elemente benoetigt.")
        elif ttype == "richtig_falsch":
            if len(task.get("richtig_falsch_aussagen", [])) < 3:
                issues.append(f"Aufgabe {tid} (richtig_falsch): mindestens 3 Aussagen benoetigt.")

        if (
            params.get("differenzierung") == "dreistufig"
            and not task.get("ist_zusatzaufgabe", False)
            and len(task.get("hilfekarten", [])) < 1
        ):
            issues.append(f"Aufgabe {tid}: Bei dreistufiger Differenzierung fehlt mindestens 1 Hilfekarte.")

    if params.get("differenzierung") == "dreistufig" and not has_bonus:
        issues.append("Differenzierung 'dreistufig' aktiv, aber es fehlt eine Zusatz-/Knobelaufgabe (ist_zusatzaufgabe=true).")

    if core_points <= 0:
        issues.append("Summe der Kernaufgaben-Punkte muss groesser als 0 sein.")

    return issues
