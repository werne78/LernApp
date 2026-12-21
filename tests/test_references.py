"""Tests for user reference material parsing (PDF, text, images) and expanded allowlist."""

from __future__ import annotations

import base64
import unittest
import zlib

from core.config import DEFAULT_ALLOWED_DOMAINS
from core.llm_client import LlamaCppClient
from core.reference_parser import extract_text_from_pdf_bytes, parse_reference_attachments


def _build_minimal_pdf(text: str) -> bytes:
    """Create a tiny valid FlateDecode PDF containing a single text stream."""
    stream_content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("cp1252")
    compressed = zlib.compress(stream_content)
    return (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Length " + str(len(compressed)).encode("ascii") + b" /Filter /FlateDecode >>\n"
        b"stream\n" + compressed + b"\nendstream\nendobj\n%%EOF\n"
    )


class TestReferenceParser(unittest.TestCase):
    def test_extracts_text_from_flatedecode_pdf(self) -> None:
        pdf_bytes = _build_minimal_pdf("Chlorophyll faerbt Blaetter gruen.")
        extracted = extract_text_from_pdf_bytes(pdf_bytes)
        self.assertIn("Chlorophyll faerbt Blaetter gruen.", extracted)

    def test_parses_pdf_text_and_image_attachments(self) -> None:
        pdf_b64 = base64.b64encode(_build_minimal_pdf("Schulbuch Merksatz Fotosynthese")).decode("ascii")
        txt_b64 = base64.b64encode("Eigene Notiz: Lichtenergie wird gespeichert.".encode("utf-8")).decode("ascii")
        png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR").decode("ascii")

        block, images, quellen = parse_reference_attachments(
            attachments=[
                {"name": "buchseite.pdf", "mime": "application/pdf", "data_base64": pdf_b64},
                {"name": "notizen.txt", "mime": "text/plain", "data_base64": txt_b64},
                {"name": "skizze.png", "mime": "image/png", "data_base64": png_b64},
            ],
            inline_text="Direkteingabe: Sauerstoff entsteht als Nebenprodukt.",
        )

        self.assertIn("PRAEFERIERTE EIGENE REFERENZMATERIALIEN", block)
        self.assertIn("Schulbuch Merksatz Fotosynthese", block)
        self.assertIn("Lichtenergie wird gespeichert", block)
        self.assertIn("Sauerstoff entsteht als Nebenprodukt", block)
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0]["data_url"].startswith("data:image/png;base64,"))
        self.assertEqual(len(quellen), 4)

    def test_expanded_educational_allowlist_contains_key_resources(self) -> None:
        for domain in ("serlo.org", "leifichemie.de", "hanisauland.de", "dhm.de", "lehrplan.ch"):
            self.assertIn(domain, DEFAULT_ALLOWED_DOMAINS)

    def test_extract_json_handles_think_blocks_and_trailing_commas(self) -> None:
        raw = '<think>Ich nutze Platzhalter {1} und {2}.</think>\n```json\n{"a": 1, "b": [1, 2,],}\n```'
        parsed = LlamaCppClient._extract_json_object(raw)
        self.assertEqual(parsed, {"a": 1, "b": [1, 2]})


if __name__ == "__main__":
    unittest.main()
