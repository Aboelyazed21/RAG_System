"""HTTP API and UI server for the academic advisor.

This is a thin layer, not a second implementation. Every answer comes from
``csc4103.agent.Agent``: the same parser, the same rule engine, the same BM25
retriever, the same composer. The server only:

  * hands the agent a student record,
  * turns the answer object into JSON (rules, premises, sources, hits),
  * crops the cited passage out of the regulation PDF so the UI can show it.

The Streamlit app in ``app/streamlit_app.py`` is untouched and keeps working;
this server imports the package alongside it.

Run:
    python -m web.server            # http://127.0.0.1:8000
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from csc4103 import arabic as ARB
from csc4103 import config as cfg
from csc4103.agent import build_agent
from csc4103.corpus import load_graph
from csc4103.rules import Facts

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
CACHE = Path("/tmp/csc4103-web-cache")
CACHE.mkdir(parents=True, exist_ok=True)

RECORD = json.loads((HERE / "record.json").read_text(encoding="utf-8"))
ARTICLES = json.loads(cfg.ARTICLES_JSON.read_text(encoding="utf-8"))
GRAPH_JSON = json.loads(cfg.GRAPH_JSON.read_text(encoding="utf-8"))

SUGGESTED = [
    {"q": "لو خدت ١٢ ساعة كمان بمعدل B، الـCGPA هيبقى كام؟", "hint": "تحليل بالأرقام", "icon": "chart"},
    {"q": "معدلي 3.0، إيه تقديري؟", "hint": "جرّب بأرقامك انت", "icon": "star"},
    {"q": "كم الحد الأقصى للساعات في الفصل ده؟", "hint": "العبء الدراسي", "icon": "scale"},
    {"q": "ينفع أسجل AIN4102؟", "hint": "متطلبات سابقة", "icon": "route"},
    {"q": "إيه اللي بيفتحه CSB1101؟", "hint": "المقررات اللي بعديه", "icon": "graph"},
    {"q": "كم نسبة الحضور المطلوبة؟", "hint": "الحضور والغياب", "icon": "eye"},
    {"q": "إيه شروط التدريب الميداني؟", "hint": "التدريب والمشروع", "icon": "layers"},
    {"q": "متى بيتحط الطالب تحت الملاحظة؟", "hint": "الإنذار الأكاديمي", "icon": "alert"},
    {"q": "عدّيت ١٢٠ ساعة، فاضل إيه للتخرج؟", "hint": "خطة التخرج", "icon": "clock"},
]

# ---------------------------------------------------------------- the engine
AGENT = build_agent(lang="ar")
GRAPH = load_graph()
COUNTS = GRAPH.counts()
ANSWERS: dict = {}          # id -> payload, so a WHY page survives a refresh


def make_facts(record: dict) -> Facts:
    """The demo record as facts, with each value marked as coming from the record.

    The mark matters: a question that states its own CGPA overrides the record for that answer,
    and the answer then has to say which of the two numbers it used.
    """
    f = Facts()
    f.cgpa = record.get("cgpa")
    f.credits_passed = record.get("credits_passed")
    f.registered_hours = record.get("registered_hours")
    f.attendance = record.get("attendance")
    f.passed = set(record.get("passed") or [])
    f.semester = record.get("semester") or "fall"
    f.level = record.get("level")
    f.sources = {name: "record" for name, value in (
        ("cgpa", f.cgpa), ("credits_passed", f.credits_passed),
        ("registered_hours", f.registered_hours), ("attendance", f.attendance),
        ("level", f.level), ("passed", f.passed), ("semester", f.semester)) if value}
    return f


def parse_trace(trace: list) -> dict:
    """Pull the Arabic rule title, premises, derived fact and conclusion out of the trace lines."""
    rules, cur = {}, None
    for line in trace:
        m = re.match(r"^(R\d+)\s+(.*?)\s+->\s+(PASS|FAIL|WARN|INFO|UNKNOWN)", line)
        if m:
            cur = m.group(1)
            rules[cur] = {"title_ar": m.group(2).strip(), "premises_ar": [],
                          "message_ar": "", "derived_ar": ""}
            continue
        if cur is None:
            continue
        t = line.strip()
        if t.startswith("لأن "):
            body = t[4:]
            mm = re.match(r"^(.*?)\s*\[(.*)\]$", body)
            rules[cur]["premises_ar"].append({
                "text": (mm.group(1) if mm else body).strip(),
                "source": (mm.group(2) if mm else "").strip(),
            })
        elif t.startswith("مشتق "):
            rules[cur]["derived_ar"] = t[5:].strip()
        elif t.startswith("إذن:"):
            rules[cur]["message_ar"] = t[5:].strip()
    return rules


def rule_json(o, relevant: set, parsed: dict) -> dict:
    ar = parsed.get(o.rule_id) or {}
    return {
        "id": o.rule_id, "title": o.title, "status": o.status, "severity": o.severity,
        "article": o.article, "page": o.page, "message": o.message, "blocks": o.blocks,
        "relevant": o.rule_id in relevant,
        "premises": [{"text": p.text, "source": p.source} for p in o.premises],
        "derived": o.derived,
        "title_ar": ARB.title(o.rule_id, o.title),
        "message_ar": ar.get("message_ar") or ARB.message(o.message),
        "premises_ar": ar.get("premises_ar") or [],
        "derived_ar": ar.get("derived_ar") or "",
    }


try:
    from csc4103.general import Generalist, looks_academic
    from csc4103.models import Registry, RoleRouter
    from csc4103.stated import parse_stated
    GENERAL = Generalist(RoleRouter(Registry.load()))
except Exception:                                    # never let the general mode stop the advisor
    Generalist = None
    GENERAL = None
    def looks_academic(*a, **k):
        return True
    parse_stated = None


def ask(question: str, record: Optional[dict] = None, mode: str = "advisor") -> dict:
    question = (question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="empty question")
    record = record or RECORD
    t0 = time.perf_counter()
    a = AGENT.answer(question, facts=make_facts(record), lang="ar")
    ms = round((time.perf_counter() - t0) * 1000, 1)
    relevant = set(a.sections.get("relevant") or [])
    parsed = parse_trace(a.trace)
    payload = {
        "id": "a%d" % (abs(hash((question, json.dumps(record, sort_keys=True)))) % 10**10),
        "question": question,
        "intent": a.intent,
        "mode": a.sections.get("mode", "rules"),
        "verdict": a.verdict,
        "answer": a.sections["answer"],
        "meaning": a.sections["meaning"],
        "next": a.sections["next"],
        "sources": a.citations,
        "trace": a.trace,
        "relevant": sorted(relevant),
        # an answer the engine refused or asked a question for ran no rule, so it has no outcomes
        "rules": [rule_json(o, relevant, parsed) for o in (a.run.outcomes if a.run else [])],
        "facts_derived": (a.run.facts_derived if a.run else {}),
        "hits": [{"citation": h.citation(), "page": h.page, "score": h.score,
                  "coverage": h.coverage, "kind": h.chunk["kind"],
                  "title": h.chunk.get("title", ""), "text": h.chunk.get("text", "")}
                 for h in a.hits],
        "generated_by": a.generated_by,
        "generated_note": a.generated_note,
        # the analysis: several rules reasoned over together, computed by the engine, printed in
        # the answer and handed over structured here so the WHY page can lay it out
        "analysis": a.sections.get("analysis"),
        "analysis_text": a.sections.get("analysis_text") or "",
        # what the answer used, and whether each value came from the question or the record
        "facts_used": a.sections.get("facts_used") or [],
        "fact_lines": a.sections.get("fact_lines") or [],
        "stated": a.sections.get("payload", {}).get("stated") or [],
        "ms": ms,
    }
    # general mode: only when the question cannot touch the student's academic situation
    if (mode or "").lower() == "general" and GENERAL is not None and parse_stated is not None:
        best = max([h.score for h in a.hits] or [0.0])
        stated = parse_stated(question)
        if looks_academic(question, a.intent, stated, best):
            payload["general_handover"] = True
        else:
            general = GENERAL.answer(question, "ar")
            if general:
                payload.update({
                    "verdict": "general", "mode": "general", "general": True,
                    "answer": general["answer"], "meaning": "", "next": "",
                    "sources": [], "rules": [], "analysis": None, "analysis_text": "",
                    "hits": [], "trace": [],
                    "generated_by": "model",
                    "generated_note": ("إجابة عامة من الموديل · مش من اللائحة · "
                                       "مش حجة في قرار أكاديمي"),
                    "ms": ms,
                })
            else:
                payload["general_handover"] = True
    ANSWERS[payload["id"]] = payload
    if len(ANSWERS) > 200:
        for k in list(ANSWERS)[:-200]:
            ANSWERS.pop(k, None)
    return payload


# ------------------------------------------------------- the regulation pages
@lru_cache(maxsize=1)
def _pdf():
    import pymupdf
    return pymupdf.open(str(cfg.PDF))


def page_png(n: int, width: int = 1500) -> Path:
    """Render one printed page of the regulation, cached on disk."""
    out = CACHE / f"page-{n}-{width}.png"
    if out.exists():
        return out
    import pymupdf
    doc = _pdf()
    if not 1 <= n <= doc.page_count:
        raise HTTPException(status_code=404, detail="no such page")
    page = doc[n - 1]
    zoom = width / page.rect.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
    pix.save(out)
    return out


def article_crop(article_key: str, width: int = 1500) -> Path:
    """Crop the passage of one article out of its printed page, cached on disk."""
    art = _article(article_key)
    base = str(art["article"]).split("(")[0]
    page_no = int(art["page"])
    out = CACHE / f"art-{base}-p{page_no}-{width}.png"
    if out.exists():
        return out
    import pymupdf
    doc = _pdf()
    page = doc[page_no - 1]
    # every heading "مادة (n)" on the page, so the crop stops at the next article
    heads = []
    for b in page.get_text("blocks"):
        m = re.search(r"مادة\s*\((\d+)\)", b[4])
        if m and b[3] - b[1] < 40:
            heads.append((m.group(1), b[1]))
    heads.sort(key=lambda x: x[1])
    y0, y1 = 30.0, page.rect.height - 30.0
    for i, (num, top) in enumerate(heads):
        if num == base:
            y0 = max(30.0, top - 14)
            y1 = heads[i + 1][1] - 6 if i + 1 < len(heads) else page.rect.height - 46
            break
    clip = pymupdf.Rect(28, y0, page.rect.width - 28, min(page.rect.height - 30, y1 + 4))
    zoom = width / clip.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip)
    pix.save(out)
    return out


def _article(key: str) -> dict:
    key = str(key).strip()
    for a in ARTICLES:
        if str(a["article"]) == key or str(a["article"]).split("(")[0] == key:
            return a
    raise HTTPException(status_code=404, detail="no such article")


# ------------------------------------------------------------------- the app
app = FastAPI(title="CSC4103 academic advisor", docs_url="/api/docs")


class AskIn(BaseModel):
    question: str
    record: Optional[dict] = None
    mode: str = "advisor"


@app.get("/api/bootstrap")
def bootstrap():
    return {
        "record": RECORD,
        "stats": {
            "courses": COUNTS["courses"], "edges": COUNTS["edges"],
            "chunks": len(AGENT.retriever.chunks), "articles": len(ARTICLES),
            "rules": len(AGENT.engine.rules), "pages": _pdf().page_count,
        },
        "suggested": SUGGESTED,
        "titles": {n["id"]: {"ar": n.get("title_ar") or n["title_en"], "en": n["title_en"],
                             "page": n.get("page"), "credits": n.get("credit_h"),
                             "level": n.get("level"), "semester": n.get("semester")}
                   for n in GRAPH_JSON["nodes"]},
        "articles": [{"article": a["article"], "page": a["page"], "title_en": a["title_en"],
                      "text_ar": a["text_ar"], "tags": a["tags"]} for a in ARTICLES],
    }


@app.post("/api/ask")
def api_ask(body: AskIn):
    return ask(body.question, body.record, body.mode)


class ExportIn(BaseModel):
    """The answer to export: its id in this session, or the payload the page is holding."""
    answer_id: str = ""
    payload: Optional[dict] = None


@app.post("/api/export")
def api_export(body: ExportIn):
    """The answer as a PDF, made here so the student never meets a print dialog."""
    from csc4103 import pdfexport
    src = ANSWERS.get(body.answer_id) if body.answer_id else None
    src = src or body.payload
    if not src:
        raise HTTPException(status_code=404, detail="no answer to export")
    data = pdfexport.render(src, lang="ar")
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition":
                             f'attachment; filename="{pdfexport.filename(src)}"'})


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


STREAM_DELAY = float(os.environ.get("CSC4103_STREAM_DELAY", "0.012"))


def _chunks(text: str, size: int = 18):
    """The answer in small pieces on word boundaries, so the page can type it out."""
    words = str(text or "").split(" ")
    buf = ""
    for word in words:
        buf = (buf + " " + word) if buf else word
        if len(buf) >= size:
            yield buf
            buf = ""
    if buf:
        yield buf


@app.post("/api/ask/stream")
def api_ask_stream(body: AskIn):
    """The same answer, delivered as it is written out: meta, then chunks, then the payload."""
    def gen():
        try:
            payload = ask(body.question, body.record, body.mode)
        except HTTPException as exc:
            yield _sse("error", {"detail": str(exc.detail)})
            return
        yield _sse("meta", {"verdict": payload["verdict"], "intent": payload["intent"],
                            "general": bool(payload.get("general"))})
        for piece in _chunks(payload.get("answer") or ""):
            yield _sse("chunk", {"text": piece})
            time.sleep(STREAM_DELAY)
        yield _sse("done", payload)
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/answer/{answer_id}")
def api_answer(answer_id: str):
    a = ANSWERS.get(answer_id)
    if not a:
        raise HTTPException(status_code=404, detail="answer not in this session")
    return a


@app.get("/api/graph")
def api_graph():
    return {"meta": GRAPH_JSON["meta"], "nodes": GRAPH_JSON["nodes"],
            "edges": GRAPH_JSON["edges"],
            "dangling": GRAPH_JSON.get("dangling_prerequisite_codes", []),
            "counts": COUNTS}


@app.get("/api/article/{article}")
def api_article(article: str):
    a = _article(article)
    return {"article": a["article"], "page": a["page"], "title_en": a["title_en"],
            "text_ar": a["text_ar"], "text_en": a["text_en"], "tags": a["tags"],
            "image": f"/img/article/{a['article']}.png"}


@app.get("/img/page/{n}.png")
def img_page(n: int):
    return FileResponse(page_png(n), media_type="image/png")


@app.get("/img/article/{article}.png")
def img_article(article: str):
    return FileResponse(article_crop(article), media_type="image/png")


@app.get("/regulation.pdf")
def regulation_pdf():
    return FileResponse(cfg.PDF, media_type="application/pdf", filename="BUA-AIDM-regulation-2023.pdf")


@app.get("/api/health")
def health():
    return {"ok": True, "chunks": len(AGENT.retriever.chunks), "rules": len(AGENT.engine.rules)}


app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")


if __name__ == "__main__":
    import os
    import uvicorn
    # 127.0.0.1 for a local run; a container sets HOST=0.0.0.0 and its own PORT.
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8000")))
