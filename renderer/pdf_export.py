"""Exports print-ready DIN-A4 HTML files to PDF using local Microsoft Edge or Chrome Headless."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BROWSER_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def find_chromium_binary() -> str | None:
    for path_str in BROWSER_CANDIDATES:
        if Path(path_str).is_file():
            return path_str
    for cmd in ("msedge", "chrome", "chromium"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def export_html_to_pdf(html_path: Path, pdf_path: Path | None = None) -> Path | None:
    """Convert a single local HTML file to PDF. Returns pdf_path on success, None if unavailable."""
    browser = find_chromium_binary()
    if not browser:
        return None

    target_pdf = pdf_path or html_path.with_suffix(".pdf")
    if target_pdf.exists():
        target_pdf.unlink()

    with tempfile.TemporaryDirectory(prefix="lern_pdf_profile_") as profile_dir:
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={profile_dir}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={target_pdf.resolve()}",
            html_path.resolve().as_uri(),
        ]
        try:
            subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None

    if target_pdf.is_file() and target_pdf.stat().st_size > 500:
        return target_pdf
    return None


def export_directory_pdfs(package_dir: Path) -> list[Path]:
    """Convert all druck_*.html files in package_dir to PDF."""
    created: list[Path] = []
    for html_file in sorted(package_dir.glob("druck_*.html")):
        pdf_file = export_html_to_pdf(html_file)
        if pdf_file:
            created.append(pdf_file)
    return created


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python renderer/pdf_export.py <package_dir>", file=sys.stderr)
        return 1
    pkg_dir = Path(sys.argv[1]).resolve()
    if not pkg_dir.is_dir():
        print(f"Ordner nicht gefunden: {pkg_dir}", file=sys.stderr)
        return 1
    pdfs = export_directory_pdfs(pkg_dir)
    if not pdfs:
        print(
            "Hinweis: Direkter PDF-Export konnte in dieser Umgebung nicht ausgefuehrt werden "
            "(ggf. Browser-Sandbox-Einschraenkung). Die druck_*.html-Dateien koennen jederzeit "
            "per Browser-Druckdialog als DIN-A4-PDF gespeichert werden."
        )
        return 2
    for p in pdfs:
        print(f"PDF erstellt: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
