"""Turn the two sources into one corpus.

  the spreadsheet  -> courses, prerequisite rows, and the graph built from them
  the regulation   -> one chunk per article (clean text) and one per page (raw text layer)
                      plus one chunk per course, whose id is course:CODE

Every chunk carries the page it came from, because every answer has to cite one.
"""
from __future__ import annotations

import csv
import json
import os
import re
from typing import Optional

from . import config
from .graph import Course, CourseGraph, level_number, semester_number

COURSE_HEADERS = ["Code", "Course title (English)", "Course title (Arabic)", "Theory h", "Practical h",
                  "Credit h", "Requirement type", "Programme(s)", "Level", "Semester", "Source page(s)", "Note"]
PREREQ_HEADERS = ["Course code", "Course title", "Prerequisite code", "Prerequisite title",
                  "Course description (p.)", "Requirement table (p.)", "Study plan (p.)", "Status"]


def _text(v) -> str:
    if v is None:
        return ""
    return str(v).strip()


def _int(v) -> Optional[int]:
    s = _text(v)
    return int(s) if s.isdigit() else None


def _programmes(v) -> list:
    s = _text(v)
    if not s:
        return []
    if s.lower().startswith("all programme"):
        return ["All programmes"]
    return [p.strip() for p in s.split(";") if p.strip()]


def _rows_from_xlsx(path: str) -> tuple[list[dict], list[dict]]:
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        out = []
        for sheet in ("Courses", "Prerequisites"):
            rows = list(wb[sheet].iter_rows(values_only=True))
            header = [_text(h) for h in rows[0]]
            out.append([dict(zip(header, r)) for r in rows[1:] if any(v not in (None, "") for v in r)])
        return out[0], out[1]
    finally:
        wb.close()


def _rows_from_csv(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if any(v for v in r.values())]


def load_raw() -> tuple[list[dict], list[dict], str]:
    """Course rows and prerequisite rows, from the workbook or the CSV snapshot."""
    if os.path.exists(config.XLSX):
        try:
            courses, prereqs = _rows_from_xlsx(config.XLSX)
            return courses, prereqs, "xlsx"
        except ImportError:
            pass
    return (_rows_from_csv(config.COURSES_CSV), _rows_from_csv(config.PREREQS_CSV), "csv")


def load_courses() -> list[Course]:
    rows, _, _ = load_raw()
    out = []
    for r in rows:
        code = _text(r.get("Code")).upper()
        if not code:
            continue
        out.append(Course(
            code=code,
            title_en=_text(r.get("Course title (English)")),
            title_ar=_text(r.get("Course title (Arabic)")),
            theory_h=_int(r.get("Theory h")),
            practical_h=_int(r.get("Practical h")),
            credit_h=_int(r.get("Credit h")),
            requirement_type=_text(r.get("Requirement type")),
            programmes=_programmes(r.get("Programme(s)")),
            level=level_number(r.get("Level")),
            semester=semester_number(r.get("Semester")),
            pages=_text(r.get("Source page(s)")),
            note=_text(r.get("Note")),
        ))
    return out


def load_prereq_rows() -> list[dict]:
    _, rows, _ = load_raw()
    out = []
    for r in rows:
        if not _text(r.get("Course code")):
            continue
        out.append({
            "course_code": _text(r.get("Course code")).upper(),
            "course_title": _text(r.get("Course title")),
            "prereq_code": _text(r.get("Prerequisite code")),
            "prereq_title": _text(r.get("Prerequisite title")),
            "desc_page": _text(r.get("Course description (p.)")),
            "table_page": _text(r.get("Requirement table (p.)")),
            "plan_page": _text(r.get("Study plan (p.)")),
            "status": _text(r.get("Status")),
        })
    return out


def build_graph(policy: str = "documented", programme: Optional[str] = None) -> CourseGraph:
    return CourseGraph(load_courses(), load_prereq_rows(), policy=policy, programme=programme)


def load_graph() -> CourseGraph:
    """The exported graph when it exists, otherwise build it from the spreadsheet."""
    if os.path.exists(config.GRAPH_JSON):
        with open(config.GRAPH_JSON, encoding="utf-8") as fh:
            return CourseGraph.from_dict(json.load(fh))
    return build_graph()


# ---------------------------------------------------------------------------
# chunks
# ---------------------------------------------------------------------------
def _clean(s: str) -> str:
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def article_chunks() -> list[dict]:
    with open(config.ARTICLES_JSON, encoding="utf-8") as fh:
        arts = json.load(fh)
    out = []
    for a in arts:
        text = (f"Article {a['article']} - {a['title_en']}\n"
                f"Arabic (as printed on page {a['page']}): {a['text_ar']}\n"
                f"English rendering: {a['text_en']}\n"
                f"Keywords: {a['tags']}")
        out.append({"id": a["id"], "kind": "article", "page": a["page"], "title": a["title_en"],
                    "article": a["article"], "text": text, "tags": a["tags"],
                    "text_ar": a["text_ar"], "text_en": a["text_en"]})
    return out


def page_chunks() -> list[dict]:
    if not os.path.exists(config.PAGES_JSON):
        return []
    with open(config.PAGES_JSON, encoding="utf-8") as fh:
        pages = json.load(fh)
    out = []
    for p in pages:
        text = _clean(p["text"])
        if len(text) < 40:
            continue
        out.append({"id": f"page:{p['page']}", "kind": "page", "page": p["page"],
                    "title": f"Regulation page {p['page']}", "text": text})
    return out


def course_chunks(graph: CourseGraph) -> list[dict]:
    out = []
    for code in sorted(graph.courses):
        c = graph.courses[code]
        pre = graph.direct_prereqs(code)
        bits = [f"Course {c.code} - {c.title_en}" + (f" ({c.title_ar})" if c.title_ar else "")]
        where = []
        if c.level:
            where.append(f"Level {c.level}")
        if c.semester:
            where.append(f"Semester {c.semester}")
        if c.credit_h:
            where.append(f"{c.credit_h} credit hours")
        if c.theory_h is not None or c.practical_h is not None:
            where.append(f"{c.theory_h or 0} theory + {c.practical_h or 0} practical hours")
        if where:
            bits.append(", ".join(where) + ".")
        if c.requirement_type:
            bits.append(f"Requirement type: {c.requirement_type}.")
        if c.programmes:
            bits.append("Programme(s): " + "; ".join(c.programmes) + ".")
        if pre:
            bits.append("Prerequisite(s): " + "; ".join(f"{p['code']} {p['title']}" for p in pre) + ".")
        else:
            bits.append("Prerequisite(s): none recorded in the regulation.")
        if graph.dangling.get(code):
            bits.append("Prerequisite code(s) printed but not found as a course: "
                        + ", ".join(graph.dangling[code]) + ".")
        if c.pages:
            bits.append(f"Source page(s): {c.pages}.")
        if c.note:
            bits.append(f"Note from the source: {c.note}")
        out.append({"id": f"course:{code}", "kind": "course", "code": code, "page": c.page,
                    "title": c.label(), "text": " ".join(bits)})
    return out


def build_chunks(graph: Optional[CourseGraph] = None) -> list[dict]:
    graph = graph or load_graph()
    return course_chunks(graph) + article_chunks() + page_chunks()


def save_graph(graph: CourseGraph, path=None) -> str:
    path = path or config.GRAPH_JSON
    graph.write_json(path)
    return str(path)
