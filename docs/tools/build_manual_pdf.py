#!/usr/bin/env python3
"""Build a single offline PDF (docs/open-tcad-manual.pdf) from the MkDocs chapters via headless Chrome.

Reads the chapter order from mkdocs.yml, renders the Markdown pages with the manual's own converter
and extensions (Python-Markdown, `pip install mkdocs pymdown-extensions`) into one print-styled HTML
document, lets headless google-chrome/chromium typeset the formulas with MathJax (from the web, as the
online manual does) and prints it to PDF. It fails when a formula stays raw TeX, a chapter or a picture
is missing, or the text of the finished PDF (read with pdftotext) lacks a chapter or shows TeX.
"""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from html import unescape
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[2]
MKDOCS = ROOT / "mkdocs.yml"
DOCS = ROOT / "docs"
OUT_PDF = DOCS / "open-tcad-manual.pdf"
SITE = "https://cnassar82.github.io/Open_TCAD/manual/"
MATHJAX = "https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"      # the online manual's, drawn as outlines

PRINT_CSS = """
@page { size: letter; margin: 18mm 16mm; }
body { font-family: "DejaVu Sans", Arial, sans-serif; font-size: 10pt; line-height: 1.48; color: #1a202c; max-width: 780px; margin: 0 auto; }
h1 { font-size: 20pt; border-bottom: 2px solid #2b6cb0; padding-bottom: 4pt; page-break-before: always; color: #1a365d; }
body > section:first-of-type h1 { page-break-before: auto; }
h2 { font-size: 14pt; color: #2b6cb0; margin-top: 16pt; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #2d3748; page-break-after: avoid; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8.8pt; background: #edf2f7; padding: 1px 3px; border-radius: 3px; }
img { max-width: 100%; max-height: 210mm; }
.admonition { border-left: 3px solid #dd6b20; background: #fffaf0; margin: 8pt 0; padding: 4pt 10pt; }
.admonition-title { font-weight: 700; margin: 2pt 0; }
mjx-container svg { max-width: 100%; }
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


def slug(path: Path) -> str:
    return "ch-" + re.sub(r"[^a-z0-9]+", "-", path.relative_to(DOCS).with_suffix("").as_posix().lower())


def one_document(body: str, path: Path, chapters: set[Path]) -> str:
    """A chapter's HTML as part of one document: unique heading ids, links to other chapters as jumps,
    images by their full address (it is printed from a temporary folder), other files on the website."""
    def link(m):
        target, _, anchor = m[1].partition("#")
        if re.match(r"\w+:", target):
            return m[0]
        page = (path.parent / target).resolve() if target else path
        if page in chapters:
            return f'href="#{slug(page)}{"--" + anchor if anchor else ""}"'
        return f'href="{SITE}{page.relative_to(DOCS).as_posix()}{"#" + anchor if anchor else ""}"'
    body = re.sub(r'(<h[1-6] id=")', rf"\1{slug(path)}--", body)
    body = re.sub(r'href="([^"]*)"', link, body)
    return re.sub(r'(<img [^>]*src=")(?!\w+:)([^"]+)', lambda m: m[1] + (path.parent / m[2]).resolve().as_uri(), body)


def missing_pictures(html: str) -> list[str]:
    """Pictures of the document that are not files here."""
    files = (unquote(urlparse(src).path) for src in re.findall(r'<img [^>]*src="(file:[^"]+)"', html))
    return sorted({f for f in files if not Path(f).is_file()})


def pdf_problems(pdf: Path, titles: list[str]) -> list[str]:
    """What the finished PDF lacks: a chapter's heading, or typeset formulas (raw TeX in its text)."""
    done = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True)
    if done.returncode:
        return [f"pdftotext cannot read it: {done.stderr.strip()}"]
    text = " ".join(done.stdout.split())
    letters = lambda t: re.sub(r"\W+", "", t)            # a title may wrap, also at a hyphen
    problems = [f"no chapter '{t}'" for t in titles if letters(t) not in letters(text)]
    raw = re.search(r"\\(?:frac|mathrm|text|sqrt|cdot|left|begin)\b", text)
    return problems + ([f"raw TeX: …{text[max(0, raw.start() - 40):raw.end() + 40]}…"] if raw else [])


def version() -> str:
    """The newest release named in What's New."""
    m = re.search(r"(?m)^## Open TCAD v(\S+)", (DOCS / "whats-new.md").read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def main() -> int:
    try:
        import markdown
        import pymdownx.arithmatex  # noqa: F401
    except ImportError:
        print("ERROR: the PDF manual needs `pip install mkdocs pymdown-extensions`.", file=sys.stderr)
        return 1

    chrome = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
    if not chrome:
        print("ERROR: google-chrome or chromium is required to print the PDF manual.", file=sys.stderr)
        return 1
    if not shutil.which("pdftotext"):
        print("ERROR: pdftotext (poppler-utils) is required to check the finished PDF.", file=sys.stderr)
        return 1

    sections, headings = [], []
    pages = nav_pages()
    chapters = {path for _, path in pages}
    for title, path in pages:
        if not path.is_file():
            print(f"ERROR: missing manual chapter {path}", file=sys.stderr)
            return 1
        body = markdown.markdown(path.read_text(encoding="utf-8"), extensions=["admonition", "tables", "toc", "fenced_code",
                                 "pymdownx.arithmatex"], extension_configs={"pymdownx.arithmatex": {"generic": True}})
        first = re.search(r"(?s)<h1[^>]*>(.*?)</h1>", body)
        if first:
            plain = re.sub(r'(?s)<span class="arithmatex">.*', "", first[1])      # up to a formula
            headings.append(unescape(re.sub(r"<[^>]+>", "", plain)).strip())
        else:
            print(f"ERROR: {path} has no title.", file=sys.stderr)
            return 1
        sections.append(f'<section id="{slug(path)}" data-chapter="{title}">\n{one_document(body, path, chapters)}\n</section>')
    if lost := missing_pictures("".join(sections)):
        print("ERROR: missing pictures: " + ", ".join(lost), file=sys.stderr)
        return 1
    formulas = sum(len(re.findall(r'class="arithmatex"', section)) for section in sections)

    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>Open TCAD Manual (v{version()})</title>"
        f"<style>{PRINT_CSS}</style>"
        f"<script>{(DOCS / 'javascripts/mathjax.js').read_text(encoding='utf-8')}</script><script src='{MATHJAX}'></script>"
        "</head><body>"
        "<div class='cover'><h1>Open TCAD User Manual</h1>"
        f"<p>Version {version()} — Semiconductor Process &amp; Device Simulation Suite "
        "(Wafer Fab, SUPREM-IV, Genius)</p></div>"
        + "\n".join(sections)
        + "</body></html>"
    )

    with tempfile.TemporaryDirectory(prefix="open-tcad-manual-") as tmp:
        html_path = Path(tmp) / "manual.html"
        html_path.write_text(html, encoding="utf-8")
        run = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox"]
        dom = subprocess.run([*run, "--virtual-time-budget=120000", "--dump-dom", html_path.as_uri()],
                             capture_output=True, text=True).stdout
        typeset = len(re.findall(r"<mjx-container", dom))
        if typeset != formulas or "data-mjx-error" in dom:
            print(f"ERROR: MathJax typeset {typeset} of {formulas} formulas (it is loaded from the web)"
                  + ("; one has a TeX error." if "data-mjx-error" in dom else "."), file=sys.stderr)
            return 1
        html_path.write_text(re.sub(r"(?s)<script\b.*?</script>", "", dom), encoding="utf-8")
        res = subprocess.run([*run, f"--print-to-pdf={OUT_PDF}", "--no-pdf-header-footer", html_path.as_uri()],
                             capture_output=True, text=True)
        if res.returncode != 0 or not OUT_PDF.is_file():
            print(res.stderr, file=sys.stderr)
            return 1
    if problems := pdf_problems(OUT_PDF, headings):
        print("ERROR: the PDF is not complete: " + "; ".join(problems), file=sys.stderr)
        return 1
    print(f"Built {OUT_PDF.relative_to(ROOT)} ({OUT_PDF.stat().st_size // 1024} KB, {len(sections)} chapters).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
