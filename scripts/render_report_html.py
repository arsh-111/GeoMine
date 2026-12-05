"""Render REPORT.md to a print-ready A4 HTML file for the <= 4-page check (CLAUDE.md §13).

Runs in the pipeline image (markdown-it-py is available there). Print the HTML to PDF with headless Chrome
and count pages, e.g. (PowerShell, host):

  docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/render_report_html.py
  & "C:/Program Files/Google/Chrome/Application/chrome.exe" --headless --disable-gpu `
      --no-pdf-header-footer --print-to-pdf=reports/REPORT_print.pdf reports/REPORT_print.html

Print settings are fixed here (A4, 14 mm margins, 9.5 pt body, 8 pt tables) so the page count is reproducible.
"""

from __future__ import annotations

from pathlib import Path

from markdown_it import MarkdownIt

REPO = Path(__file__).resolve().parents[1]
CSS = """
@page { size: A4; margin: 14mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 9.5pt; line-height: 1.32; color: #111; }
h1 { font-size: 14pt; margin: 0 0 4pt; } h2 { font-size: 11.5pt; margin: 9pt 0 3pt; }
p, ul, ol { margin: 3pt 0; } li { margin: 1pt 0; } ul, ol { padding-left: 16pt; }
table { border-collapse: collapse; font-size: 8pt; margin: 4pt 0; }
th, td { border: 1px solid #bbb; padding: 1.5pt 4pt; text-align: left; }
th { background: #eee; } img { width: 62%; display: block; margin: 4pt auto; }
code { font-size: 8.5pt; }
"""


def main() -> None:
    md = (REPO / "REPORT.md").read_text(encoding="utf-8")
    # image paths are repo-relative in REPORT.md; the HTML is written to reports/
    md = md.replace("](reports/figures/", "](figures/")
    body = MarkdownIt("commonmark").enable("table").render(md)
    head = f'<meta charset="utf-8"><style>{CSS}</style>'
    html = f"<!DOCTYPE html><html><head>{head}</head><body>{body}</body></html>"
    out = REPO / "reports/REPORT_print.html"
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out.relative_to(REPO)} ({len(md.split())} words in REPORT.md)")


if __name__ == "__main__":
    main()
