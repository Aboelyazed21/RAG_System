"""The course graph, in plain Python so it runs anywhere.

Nodes are courses. An edge a -> b means "a must be passed before b", the same
direction the knowledge-and-data component used, so both components agree.

    prerequisites of b = walk edges backwards (b's ancestors)
    what b unlocks     = walk edges forwards  (b's descendants)
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterable, Optional

DOCUMENTED = "documented"
STUDY_PLAN_ONLY = "study_plan_only"
RULE = "rule"
RULE_MARKER = "(non-course rule)"

_PAGE_RE = re.compile(r"p\.?\s*(\d+)")


def first_page(text: Optional[str]) -> Optional[int]:
    """The first page number inside a string like 'p.24, p.25'."""
    if not text:
        return None
    m = _PAGE_RE.search(text)
    return int(m.group(1)) if m else None


def level_number(text: Optional[str]) -> Optional[int]:
    if not text:
        return None
    m = re.search(r"(\d+)", text)
    return int(m.group(1)) if m else None


def semester_number(text: Optional[str]) -> Optional[int]:
    return level_number(text)


@dataclass
class Course:
    code: str
    title_en: str = ""
    title_ar: str = ""
    theory_h: Optional[int] = None
    practical_h: Optional[int] = None
    credit_h: Optional[int] = None
    requirement_type: str = ""
    programmes: list = field(default_factory=list)
    level: Optional[int] = None
    semester: Optional[int] = None
    pages: str = ""
    note: str = ""

    @property
    def page(self) -> Optional[int]:
        return first_page(self.pages)

    def label(self) -> str:
        return f"{self.code} {self.title_en}".strip()

    def in_programme(self, programme: Optional[str]) -> bool:
        if not programme:
            return True
        if any(p.lower().startswith("all programme") for p in self.programmes):
            return True
        return programme.upper() in [p.upper() for p in self.programmes]


class CourseGraph:
    """A directed graph of courses plus the audit of what the source got wrong."""

    def __init__(self, courses: Iterable[Course], prereq_rows: Iterable[dict],
                 policy: str = "documented", programme: Optional[str] = None):
        if policy not in ("documented", "all"):
            raise ValueError("policy must be 'documented' or 'all'")
        self.policy = policy
        self.programme = programme
        self.courses: dict[str, Course] = {c.code: c for c in courses if c.in_programme(programme)}
        self.edges: dict[tuple[str, str], dict] = {}
        self.succ: dict[str, set] = defaultdict(set)
        self.pred: dict[str, set] = defaultdict(set)
        self.dangling: dict[str, list] = defaultdict(list)   # course -> [prereq codes that are no course]
        self.rule_rows: list[dict] = []                       # rows that are rules, not edges
        self.policy_excluded: list[dict] = []

        for row in prereq_rows:
            code = row["course_code"]
            pre = row["prereq_code"]
            if pre == RULE_MARKER:
                self.rule_rows.append(row)
                continue
            if code not in self.courses:
                continue
            if pre not in self.courses:
                self.dangling[code].append(pre)
                continue
            kind = row_kind(row)
            if policy == "documented" and kind == STUDY_PLAN_ONLY:
                self.policy_excluded.append(row)
                continue
            self.edges[(pre, code)] = {"kind": kind, "page": row_page(row), "status": row.get("status", "")}
            self.succ[pre].add(code)
            self.pred[code].add(pre)

    # -- basics ------------------------------------------------------------
    def __len__(self) -> int:
        return len(self.courses)

    def has(self, code: str) -> bool:
        return code in self.courses

    def title(self, code: str) -> str:
        c = self.courses.get(code)
        return c.title_en if c else ""

    def label(self, code: str) -> str:
        return f"{code} {self.title(code)}".strip()

    def credits(self, code: str) -> Optional[int]:
        c = self.courses.get(code)
        return c.credit_h if c else None

    def counts(self) -> dict:
        kinds = defaultdict(int)
        for data in self.edges.values():
            kinds[data["kind"]] += 1
        return {
            "courses": len(self.courses),
            "edges": len(self.edges),
            "edges_documented": kinds.get(DOCUMENTED, 0),
            "edges_study_plan_only": kinds.get(STUDY_PLAN_ONLY, 0),
            "rule_rows": len(self.rule_rows),
            "dangling_codes": len(set(p for v in self.dangling.values() for p in v)),
            "dangling_rows": sum(len(v) for v in self.dangling.values()),
            "policy_excluded_rows": len(self.policy_excluded),
            "courses_without_prerequisites": len([c for c in self.courses if not self.pred[c]]),
        }

    # -- queries answered from the graph, never from text -------------------
    def direct_prereqs(self, code: str) -> list[dict]:
        if not self.has(code):
            raise KeyError(code)
        out = []
        for pre in sorted(self.pred[code]):
            e = self.edges[(pre, code)]
            out.append({"code": pre, "title": self.title(pre), "kind": e["kind"], "page": e["page"]})
        return out

    def chain_tree(self, code: str) -> list[str]:
        """Every prerequisite path down to the base courses, as tree lines."""
        if not self.has(code):
            raise KeyError(code)
        lines = [self._describe(code)]

        def walk(node: str, prefix: str, seen: tuple) -> None:
            parents = sorted(self.pred[node])
            items = [("course", p) for p in parents] + [("dangling", d) for d in self.dangling.get(node, [])]
            for i, (kind, item) in enumerate(items):
                last = i == len(items) - 1
                branch = "└── " if last else "├── "
                pad = "    " if last else "│   "
                if kind == "course":
                    e = self.edges[(item, node)]
                    tag = "documented" if e["kind"] == DOCUMENTED else "study plan only"
                    lines.append(f"{prefix}{branch}{self._describe(item)}  ({tag}, {e['page'] or 'no page'})")
                    if item in seen:
                        lines.append(f"{prefix}{pad}cycle: {item} already appears above, not expanded")
                        continue
                    walk(item, prefix + pad, seen + (item,))
                else:
                    lines.append(f"{prefix}{branch}{item}: no course with this code in the regulation")

        walk(code, "", (code,))
        return lines

    def _describe(self, code: str) -> str:
        c = self.courses.get(code)
        if c is None:
            return code
        bits = []
        if c.level:
            bits.append(f"Level {c.level}")
        if c.semester:
            bits.append(f"Semester {c.semester}")
        if c.credit_h:
            bits.append(f"{c.credit_h} h")
        return c.label() + (f"   [{', '.join(bits)}]" if bits else "")

    def ancestors(self, code: str) -> set:
        seen, stack = set(), list(self.pred[code])
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            stack.extend(self.pred[n])
        return seen

    def unlocks(self, code: str) -> list[tuple[int, str]]:
        """Everything downstream, with the fewest number of steps to reach it."""
        if not self.has(code):
            raise KeyError(code)
        depth = {code: 0}
        frontier = [code]
        while frontier:
            nxt = []
            for n in frontier:
                for m in self.succ[n]:
                    if m not in depth:
                        depth[m] = depth[n] + 1
                        nxt.append(m)
            frontier = nxt
        return sorted(((d, n) for n, d in depth.items() if n != code), key=lambda x: (x[0], x[1]))

    def longest_chain(self) -> tuple[list[str], int]:
        """The longest prerequisite chain (base course first) and how many tie with it."""
        memo: dict[str, tuple[int, list[str]]] = {}
        visiting: set = set()

        def depth_of(n: str) -> tuple[int, list[str]]:
            if n in memo:
                return memo[n]
            if n in visiting:            # a cycle: stop, do not loop
                return (0, [n])
            visiting.add(n)
            best = (1, [n])
            for p in self.pred[n]:
                d, path = depth_of(p)
                if d + 1 > best[0]:
                    best = (d + 1, path + [n])
            visiting.discard(n)
            memo[n] = best
            return best

        best = (0, [])
        for n in self.courses:
            d, path = depth_of(n)
            if d > best[0]:
                best = (d, path)
        ties = sum(1 for n in self.courses if depth_of(n)[0] == best[0])
        return best[1], ties

    def cycles(self) -> list[list[str]]:
        """Strongly connected components bigger than one node, plus self loops."""
        index: dict[str, int] = {}
        low: dict[str, int] = {}
        on_stack: dict[str, bool] = {}
        stack: list[str] = []
        out: list[list[str]] = []
        counter = [0]

        def strong(v: str) -> None:
            index[v] = low[v] = counter[0]
            counter[0] += 1
            stack.append(v)
            on_stack[v] = True
            for w in sorted(self.succ[v]):
                if w not in index:
                    strong(w)
                    low[v] = min(low[v], low[w])
                elif on_stack.get(w):
                    low[v] = min(low[v], index[w])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack[w] = False
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1 or (v in self.succ[v]):
                    out.append(sorted(comp))

        for v in sorted(self.courses):
            if v not in index:
                strong(v)
        return out

    # -- export ------------------------------------------------------------
    def to_dict(self) -> dict:
        nodes = []
        for code in sorted(self.courses):
            c = self.courses[code]
            nodes.append({
                "id": code,
                "chunk_id": f"course:{code}",     # the chunk that describes this course
                "label": c.label(),
                "title_en": c.title_en,
                "title_ar": c.title_ar,
                "credit_h": c.credit_h,
                "level": c.level,
                "semester": c.semester,
                "requirement_type": c.requirement_type,
                "programmes": c.programmes,
                "pages": c.pages,
                "page": c.page,
                "note": c.note,
                "prerequisites": sorted(self.pred[code]),
                "unresolved_prerequisites": self.dangling.get(code, []),
            })
        edges = [{"source": u, "target": v, "kind": d["kind"], "page": d["page"], "status": d["status"]}
                 for (u, v), d in sorted(self.edges.items())]
        return {
            "meta": {
                "source": "AIDM_Regulation_Course_Data.xlsx (sheets Courses, Prerequisites)",
                "edge_policy": self.policy,
                "programme_filter": self.programme,
                "edge_direction": "source must be passed before target",
                "courses": len(nodes),
                "edges": len(edges),
                "counts": self.counts(),
            },
            "nodes": nodes,
            "edges": edges,
            "dangling_prerequisite_codes": sorted({p for v in self.dangling.values() for p in v}),
            "cycles": self.cycles(),
            "rules_not_edges": [{"course": r["course_code"], "text": r.get("prereq_title", ""),
                                 "page": row_page(r)} for r in self.rule_rows],
        }

    def write_json(self, path) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=1)

    @classmethod
    def from_dict(cls, payload: dict) -> "CourseGraph":
        courses = []
        for n in payload["nodes"]:
            courses.append(Course(
                code=n["id"], title_en=n.get("title_en", ""), title_ar=n.get("title_ar", ""),
                credit_h=n.get("credit_h"), requirement_type=n.get("requirement_type", ""),
                programmes=n.get("programmes", []), level=n.get("level"),
                semester=n.get("semester"), pages=n.get("pages", ""), note=n.get("note", ""),
            ))
        rows = []
        for e in payload["edges"]:
            rows.append({"course_code": e["target"], "prereq_code": e["source"],
                         "desc_page": e.get("page", ""), "table_page": "", "plan_page": "",
                         "status": e.get("status", ""), "kind": e.get("kind")})
        g = cls(courses, rows, policy=payload["meta"].get("edge_policy", "documented"),
                programme=payload["meta"].get("programme_filter"))
        # the JSON already carries the audit results; keep them exact
        for n in payload["nodes"]:
            if n.get("unresolved_prerequisites"):
                g.dangling[n["id"]] = n["unresolved_prerequisites"]
        for r in payload.get("rules_not_edges", []):
            g.rule_rows.append({"course_code": r["course"], "prereq_code": RULE_MARKER,
                                "prereq_title": r.get("text", ""), "desc_page": r.get("page", ""),
                                "table_page": "", "plan_page": "", "status": ""})
        return g


def row_kind(row: dict) -> str:
    if row.get("kind"):
        return row["kind"]
    if row["prereq_code"] == RULE_MARKER:
        return RULE
    status = (row.get("status") or "").lower()
    return STUDY_PLAN_ONLY if status.startswith("study plan only") else DOCUMENTED


def row_page(row: dict) -> str:
    return row.get("desc_page") or row.get("table_page") or row.get("plan_page") or ""
