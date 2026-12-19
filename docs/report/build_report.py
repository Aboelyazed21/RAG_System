#!/usr/bin/env python3
"""Build docs/report/CSC4103_Report.pdf from CSC4103_Report.md.

Two steps: pandoc turns the Markdown into HTML with report.css, then wkhtmltopdf prints it to A4.
The only post-processing is a colgroup per table, because the print layout needs fixed column
widths and pandoc does not emit them for pipe tables.

    python build_report.py            # writes CSC4103_Report.pdf next to this file
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MD = HERE / "CSC4103_Report.md"
CSS = HERE / "report.css"
HTML = HERE / "_report.html"
PDF = HERE / "CSC4103_Report.pdf"

# column widths, in table order (percentages)
WIDTHS = [
    [22, 78],                      # Table 1  PEAS
    [17, 12, 71],                  # Table 2  environment
    [8, 62, 17, 13],               # Table 3  the fifteen rules
    [5, 9, 47, 11, 14, 14],        # Table 4  the ten scenarios
    [24, 18, 28, 30],              # Table 5  by slice
    [64, 36],                      # Table 6  efficiency summary
    [58, 21, 21],                  # Table 7  per-question response time
]


def add_colgroups(html: str) -> str:
    parts = html.split("<table>")
    out = [parts[0]]
    for i, chunk in enumerate(parts[1:]):
        if i < len(WIDTHS):
            cols = "".join(f'<col style="width:{w}%">' for w in WIDTHS[i])
            out.append(f"<table><colgroup>{cols}</colgroup>" + chunk)
        else:
            out.append("<table>" + chunk)
    return "".join(out)


def main() -> int:
    if not shutil.which("pandoc") or not shutil.which("wkhtmltopdf"):
        print("pandoc and wkhtmltopdf are both required", file=sys.stderr)
        return 2
    html = subprocess.run(
        ["pandoc", str(MD), "-s", "--css", str(CSS), "--metadata", "lang=en", "--columns=100"],
        check=True, capture_output=True, text=True).stdout
    HTML.write_text(add_colgroups(html), encoding="utf-8")
    subprocess.run([
        "wkhtmltopdf", "--enable-local-file-access", "--page-size", "A4",
        "-T", "15mm", "-B", "16mm", "-L", "18mm", "-R", "18mm",
        "--footer-font-name", "Liberation Sans", "--footer-font-size", "7",
        "--footer-left", "CSC4103 - AIDM regulation advisor",
        "--footer-right", "[page] / [topage]", "--footer-spacing", "4",
        str(HTML), str(PDF),
    ], check=True, capture_output=True, text=True)
    HTML.unlink(missing_ok=True)          # the intermediate is not part of the deliverable
    pages = subprocess.run(["pdfinfo", str(PDF)], capture_output=True, text=True).stdout
    line = [l for l in pages.splitlines() if l.startswith("Pages")][0]
    print(f"wrote {PDF}  ({line.strip()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
