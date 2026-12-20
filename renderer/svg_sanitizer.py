"""Strict allowlist sanitizer for inline SVG diagrams (blocks XSS, scripts, and external loads)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

ALLOWED_TAGS = {
    "svg",
    "g",
    "defs",
    "marker",
    "title",
    "desc",
    "rect",
    "circle",
    "ellipse",
    "line",
    "polyline",
    "polygon",
    "path",
    "text",
    "tspan",
}

ALLOWED_ATTRS = {
    "xmlns",
    "viewbox",
    "width",
    "height",
    "id",
    "class",
    "x",
    "y",
    "x1",
    "y1",
    "x2",
    "y2",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "d",
    "points",
    "fill",
    "fill-opacity",
    "stroke",
    "stroke-width",
    "stroke-dasharray",
    "stroke-linecap",
    "stroke-linejoin",
    "stroke-opacity",
    "opacity",
    "transform",
    "font-family",
    "font-size",
    "font-weight",
    "font-style",
    "text-anchor",
    "dominant-baseline",
    "dx",
    "dy",
    "marker-end",
    "marker-start",
    "marker-mid",
    "markerwidth",
    "markerheight",
    "refx",
    "refy",
    "orient",
    "markerunits",
    "preserveaspectratio",
}

UNSAFE_VALUE_RE = re.compile(
    r"(javascript:|vbscript:|data:|file:|https?://|expression\s*\(|url\s*\(\s*['\"]?\s*(?!#))",
    re.IGNORECASE,
)


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    return tag


def _clean_element(elem: ET.Element) -> ET.Element | None:
    tag = _local_name(elem.tag).lower()
    if tag not in ALLOWED_TAGS:
        return None

    clean_attrs: dict[str, str] = {}
    for k, v in elem.attrib.items():
        attr_name = _local_name(k)
        attr_lower = attr_name.lower()
        if attr_lower.startswith("on"):
            continue
        if attr_lower not in ALLOWED_ATTRS:
            continue
        val = str(v).strip()
        if UNSAFE_VALUE_RE.search(val):
            continue
        clean_attrs[attr_name] = val

    if tag == "svg":
        clean_attrs.setdefault("xmlns", "http://www.w3.org/2000/svg")

    new_el = ET.Element(tag, clean_attrs)
    new_el.text = elem.text
    for child in list(elem):
        cleaned_child = _clean_element(child)
        if cleaned_child is not None:
            cleaned_child.tail = child.tail
            new_el.append(cleaned_child)
    return new_el


def sanitize_svg(svg_code: str) -> str:
    """Parse and rebuild an SVG using only safe tags and attributes. Returns '' on invalid SVG."""
    if not svg_code or "<svg" not in svg_code.lower():
        return ""
    raw = svg_code.strip()
    start = raw.lower().find("<svg")
    end = raw.lower().rfind("</svg>")
    if start == -1 or end == -1:
        return ""
    fragment = raw[start : end + 6]
    try:
        root = ET.fromstring(fragment)
    except ET.ParseError:
        return ""

    cleaned = _clean_element(root)
    if cleaned is None or cleaned.tag != "svg":
        return ""
    return ET.tostring(cleaned, encoding="unicode")
