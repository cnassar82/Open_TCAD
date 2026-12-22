#!/usr/bin/env python3
"""Build a single offline PDF (docs/open-tcad-manual.pdf) from the MkDocs chapters via headless Chrome.

Reads the chapter order from mkdocs.yml, renders the Markdown pages (using mistune) into one
clean print-styled HTML document, and invokes headless google-chrome/chromium to print it to PDF.
"""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
MKDOCS = ROOT / "mkdocs.yml"
DOCS = ROOT / "docs"
OUT_PDF = DOCS / "open-tcad-manual.pdf"

PRINT_CSS = """
@page { size: letter; margin: 18mm 16mm; }
body { font-family: "DejaVu Sans", Arial, sans-serif; font-size: 10pt; line-height: 1.48; color: #1a202c; max-width: 780px; margin: 0 auto; }
h1 { font-size: 20pt; border-bottom: 2px solid #2b6cb0; padding-bottom: 4pt; page-break-before: always; color: #1a365d; }
body > section:first-of-type h1 { page-break-before: auto; }
h2 { font-size: 14pt; color: #2b6cb0; margin-top: 16pt; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #2d3748; page-break-after: avoid; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8.8pt; background: #edf2f7; padding: 1px 3px; border-radius: 3px; }
img { max-width: 100%; max-height: 210mm; }
blockquote { border-left: 3px solid #dd6b20; background: #fffaf0; margin: 8pt 0; padding: 4pt 10pt; }
pre { background: #f7fafc; border: 1px solid #cbd5e0; padding: 8pt 10pt; border-radius: 4px; white-space: pre-wrap; font-size: 8.2pt; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 10pt 0; font-size: 8.8pt; }
th, td { border: 1px solid #cbd5e0; padding: 4pt 6pt; text-align: left; vertical-align: top; }
th { background: #ebf4ff; color: #1a365d; }
blockquote { border-left: 3px solid #2b6cb0; margin: 8pt 0; padding: 4pt 10pt; background: #f7fafc; }
.cover { text-align: left; padding: 40pt 0 24pt 0; border-bottom: 3px solid #1a365d; margin-bottom: 20pt; }
.cover h1 { border: none; font-size: 26pt; page-break-before: auto; margin-bottom: 6pt; }
.cover p { font-size: 11pt; color: #4a5568; }
"""


def nav_pages() -> list[tuple[str, Path]]:
    pages: list[tuple[str, Path]] = []
    in_nav = False
    for line in MKDOCS.read_text(encoding="utf-8").splitlines():
        if line.strip() == "nav:":
            in_nav = True
            continue
        if in_nav:
            if line and not line.startswith(" "):
                break
            m = re.search(r"-\s+([^:]+):\s+(\S+\.md)\s*$", line)
            if m:
                pages.append((m.group(1).strip(), DOCS / m.group(2).strip()))
    return pages


def admonitions(text: str) -> str:
    """`!!! warning "Title"` with its indented body (a MkDocs extension) as a quote with a bold title."""
    def quote(m):
        title = m.group(2) or m.group(1).capitalize()
        body = re.sub(r"(?m)^(?: {4}|\t)", "", m.group(3)).strip().splitlines()
        return "\n".join([f"> **{title}**", ">", *(f"> {line}" for line in body)]) + "\n\n"
    return re.sub(r'(?m)^!!! (\w+)(?: "([^"]*)")?[ \t]*\n((?:(?: {4}|\t).*\n?|[ \t]*\n)+)', quote, text)


def version() -> str:
    """The newest release named in What's New."""
    m = re.search(r"(?m)^## Open TCAD v(\S+)", (DOCS / "whats-new.md").read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def main() -> int:
    try:
        import mistune
    except ImportError:
        print("ERROR: mistune is required to build the PDF manual.", file=sys.stderr)
        return 1

    chrome = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
    if not chrome:
        print("ERROR: google-chrome or chromium is required to print the PDF manual.", file=sys.stderr)
        return 1

    md = mistune.create_markdown(plugins=["table"])
    sections = []
    for title, path in nav_pages():
        if not path.is_file():
            print(f"ERROR: missing manual chapter {path}", file=sys.stderr)
            return 1
        body = md(admonitions(path.read_text(encoding="utf-8")))
        # the HTML is printed from a temporary folder: images by their full address
        body = re.sub(r'(<img src=")(?!\w+:)([^"]+)', lambda m: m.group(1) + (path.parent / m.group(2)).resolve().as_uri(), body)
        sections.append(f'<section data-chapter="{title}">\n{body}\n</section>')

    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>Open TCAD Manual (v{version()})</title>"
        f"<style>{PRINT_CSS}</style></head><body>"
        "<div class='cover'><h1>Open TCAD User Manual</h1>"
        f"<p>Version {version()} — Semiconductor Process &amp; Device Simulation Suite "
        "(Wafer Fab, SUPREM-IV, Genius)</p></div>"
        + "\n".join(sections)
        + "</body></html>"
    )

    with tempfile.TemporaryDirectory(prefix="open-tcad-manual-") as tmp:
        html_path = Path(tmp) / "manual.html"
        html_path.write_text(html, encoding="utf-8")
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--print-to-pdf={OUT_PDF}",
            "--no-pdf-header-footer",
            html_path.as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not OUT_PDF.is_file():
            print(res.stderr, file=sys.stderr)
            return 1
    print(f"Built {OUT_PDF.relative_to(ROOT)} ({OUT_PDF.stat().st_size // 1024} KB, {len(sections)} chapters).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
