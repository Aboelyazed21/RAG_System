"""The model that writes the explanation, and the rules it has to obey.

Configuration is environment only. No key is ever written into the repository.

    CSC4103_LLM=1                     master switch
    CSC4103_LLM_PROVIDER=openai       openai (any OpenAI-compatible endpoint) or gemini
    CSC4103_LLM_MODEL=gpt-4o-mini     model name for that provider
    CSC4103_LLM_API_KEY=...           the key
    CSC4103_LLM_BASE_URL=...          optional, for Groq / OpenRouter / a local server
    CSC4103_LLM_TIMEOUT=20            optional, seconds

The model is given only grounded material: the question, the verdict, the passages
that were retrieved with their pages, and the rules that fired with their WHY
trace. It may explain; it may not add a fact. After it answers, every number,
course code and page reference in its text is checked against the payload, and the
text is thrown away if one of them is new. The verdict, the fired rules and the
citations never come from the model: they are fixed before it is called.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger("csc4103.llm")

PROVIDERS = ("openai", "gemini")
DEFAULT_MODELS = {"openai": "gpt-4o-mini", "gemini": "gemini-3.5-flash-lite"}
DEFAULT_BASE = {"openai": "https://api.openai.com/v1"}

SYSTEM_PROMPT = (
    "You explain a university regulation to a student. You are given a JSON payload containing the "
    "question, the verdict, the passages retrieved from the regulation with their page numbers, and the "
    "rules that fired with their trace. Explain, for this student: what the result means for him, why it "
    "came out that way, and what to do next. Use only facts that appear in the payload. Never invent a "
    "course, a number, a threshold, a rule or a page. Never contradict the verdict. Do not add headings "
    "that claim facts the payload does not contain. Keep it under 180 words."
)


class LLMError(RuntimeError):
    """Any failure to get text out of the provider."""

    def __init__(self, msg: str = "", status: int = 0):
        super().__init__(msg)
        self.status = status


@dataclass
class LLMConfig:
    enabled: bool = False
    provider: str = "openai"
    model: str = ""
    api_key: str = ""
    base_url: str = ""
    timeout: float = 20.0
    max_tokens: int = 2000
    temperature: float = 0.2

    @classmethod
    def from_env(cls, env: Optional[dict] = None) -> "LLMConfig":
        env = os.environ if env is None else env
        gemini_key = (env.get("GEMINI_API_KEY") or "").strip()
        provider = (env.get("CSC4103_LLM_PROVIDER") or ("gemini" if gemini_key else "openai")).strip().lower()
        if provider not in PROVIDERS:
            provider = "openai"
        return cls(
            enabled=(env.get("CSC4103_LLM") or "").strip() in ("1", "true", "yes", "on"),
            provider=provider,
            model=(env.get("CSC4103_LLM_MODEL") or DEFAULT_MODELS[provider]).strip(),
            api_key=((env.get("CSC4103_LLM_API_KEY") or "").strip()
                     or (gemini_key if provider == "gemini" else "")),
            base_url=(env.get("CSC4103_LLM_BASE_URL") or DEFAULT_BASE.get(provider, "")).strip(),
            timeout=float(env.get("CSC4103_LLM_TIMEOUT") or 20),
            max_tokens=int(env.get("CSC4103_LLM_MAX_TOKENS") or 2000),
        )

    def ready(self) -> tuple:
        """(can_call, reason). The reason is what the badge and the log report."""
        if not self.enabled:
            return False, "LLM off (CSC4103_LLM is not 1)"
        if not self.api_key:
            return False, "no API key (GEMINI_API_KEY / CSC4103_LLM_API_KEY is empty)"
        if not self.model:
            return False, "no model name (CSC4103_LLM_MODEL is empty)"
        if self.provider == "openai" and not self.base_url:
            return False, "no base URL for an OpenAI-compatible provider"
        return True, f"{self.provider}/{self.model}"


# ---------------------------------------------------------------------------
# clients
# ---------------------------------------------------------------------------
_SECRET_IN_URL = re.compile(r"((?:key|api_key|apikey|access_token|token)=)[^&\s]+", re.I)


def _redact(text: str) -> str:
    """A provider error can echo the request URL. Strip any credential out of it."""
    return _SECRET_IN_URL.sub(r"\1REDACTED", str(text))


def _post(url: str, body: dict, headers: dict, timeout: float) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = _redact(exc.read().decode("utf-8", "replace"))[:300]
        raise LLMError(f"HTTP {exc.code} from {_redact(url)}: {detail}", status=exc.code) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError(f"could not reach {_redact(url)}: {_redact(exc)}") from exc
    except json.JSONDecodeError as exc:
        raise LLMError(f"the provider returned something that is not JSON: {exc}") from exc



# ---------------------------------------------------------------------------
# several keys: rotate when one is rate-limited, cool it down for a few minutes
# ---------------------------------------------------------------------------
COOLDOWN_SECONDS = 300


class KeyPool:
    def __init__(self, keys):
        seen, self.keys = set(), []
        for k in keys:
            k = (k or "").strip()
            if k and k not in seen:
                seen.add(k)
                self.keys.append(k)
        self.cool = {}          # key -> time when it may be used again
        self.i = 0
        self.lock = threading.Lock()

    def pick(self):
        """A key that is not cooling down, or None when all of them are."""
        with self.lock:
            now = time.time()
            for step in range(len(self.keys)):
                k = self.keys[(self.i + step) % len(self.keys)]
                if self.cool.get(k, 0) <= now:
                    self.i = (self.i + step) % len(self.keys)
                    return k
        return None

    def cool_down(self, key, seconds=COOLDOWN_SECONDS):
        with self.lock:
            self.cool[key] = time.time() + seconds
            if self.keys and self.keys[self.i % len(self.keys)] == key:
                self.i = (self.i + 1) % len(self.keys)

    def status(self):
        now = time.time()
        return {"keys": len(self.keys), "cooling": sum(1 for k in self.keys if self.cool.get(k, 0) > now)}


def keys_from_env(env=None, primary=""):
    env = os.environ if env is None else env
    keys = [primary, env.get("GEMINI_API_KEY", "")]
    keys += [env.get(f"GEMINI_API_KEY_{n}", "") for n in range(2, 10)]
    return keys


class OpenAICompatibleClient:
    """Any endpoint that speaks /chat/completions: OpenAI, Groq, OpenRouter, Ollama, vLLM."""

    def __init__(self, config: LLMConfig):
        self.config = config
        self.name = f"openai-compatible:{config.base_url}"

    def _once(self, prompt: str, system: Optional[str] = None, json_mode: bool = False) -> str:
        url = self.config.base_url.rstrip("/") + "/chat/completions"
        body = {
            "model": self.config.model,
            "messages": [{"role": "system", "content": system or SYSTEM_PROMPT},
                         {"role": "user", "content": prompt}],
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        if json_mode:                       # the provider then refuses to answer in prose
            body["response_format"] = {"type": "json_object"}
        data = _post(url, body, {"Authorization": f"Bearer {self.config.api_key}"}, self.config.timeout)
        try:
            choice = data["choices"][0]
            if choice.get("finish_reason") not in (None, "stop"):
                raise LLMError(f"response did not finish cleanly (finish_reason={choice['finish_reason']})")
            return choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected response shape from {self.name}") from exc


class GeminiClient:
    """Google's REST API. Different body, same contract: text in, text out."""

    def __init__(self, config: LLMConfig):
        self.config = config
        self.name = f"gemini:{config.model}"
        self.pool = KeyPool(keys_from_env(primary=config.api_key))

    def _once(self, prompt: str, system: Optional[str] = None, json_mode: bool = False) -> str:
        # the key travels in a header: a URL ends up in logs and error messages
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{self.config.model}:generateContent")
        config = {"temperature": self.config.temperature,
                  "maxOutputTokens": self.config.max_tokens}
        if json_mode:
            config["responseMimeType"] = "application/json"
        body = {
            "system_instruction": {"parts": [{"text": system or SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": config,
        }
        data = None
        while data is None:
            key = self.pool.pick()
            if key is None:
                raise LLMError("every key is cooling down", status=429)
            try:
                data = _post(url, body, {"x-goog-api-key": key}, self.config.timeout)
            except LLMError as exc:
                if exc.status in (429, 403):        # rate-limited or exhausted: next key
                    self.pool.cool_down(key)
                    continue
                raise
        cand = data["candidates"][0]
        reason = cand.get("finishReason")
        if reason and reason not in ("STOP", "FINISH_REASON_STOP"):
            raise LLMError(f"response did not finish cleanly (finishReason={reason})")
        try:
            return cand["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected response shape from {self.name}") from exc


def build_client(config: LLMConfig):
    if not config.ready()[0]:
        return None
    return GeminiClient(config) if config.provider == "gemini" else OpenAICompatibleClient(config)


_sleep = time.sleep


def _retryable(exc) -> bool:
    st = getattr(exc, "status", 0)
    return st == 429 or st >= 500 or st == 0


def complete(client, prompt: str, system: Optional[str] = None, json_mode: bool = False,
             retries: int = 3) -> str:
    """Up to `retries` retries after the first call, waiting 1s, 2s, 4s on a rate limit,
    a 5xx or a network error. Then give up: the caller falls back to the offline answer.

    `system` is passed per call instead of being swapped in a module global: the web
    server answers several questions at once, and a global would leak one request's
    prompt into another's call."""
    last = None
    for attempt in range(retries + 1):
        try:
            text = client._once(prompt, system=system, json_mode=json_mode)
            if text and text.strip():
                return text.strip()
            last = LLMError("empty completion")
        except Exception as exc:            # noqa: BLE001 - any failure means fall back
            last = exc
            log.warning("llm attempt %s failed (%s)", attempt + 1, _redact(str(exc))[:70])
            if not _retryable(exc):
                break
            if "cooling down" in str(exc):
                break                      # waiting won't help for minutes
        if attempt < retries:
            _sleep(2 ** attempt)
    raise LLMError(str(last))


# ---------------------------------------------------------------------------
# the prompt and the guardrail
# ---------------------------------------------------------------------------
def build_payload_text(sections: dict) -> str:
    """The whole grounded payload as text. The model sees this and nothing else."""
    payload = sections.get("payload") or {}
    lines = [f"QUESTION: {payload.get('question', '')}",
             f"VERDICT: {payload.get('verdict', '')}",
             "", "PASSAGES RETRIEVED (the only evidence):"]
    for p in payload.get("passages", []):
        lines.append(f"- [{p['citation']}] {p['text']}")
    lines += ["", "RULES THAT FIRED:"]
    for r in payload.get("rules", []):
        lines.append(f"- {r['id']} {r['title']} -> {r['status']} (Art {r['article']}, p.{r['page']}): "
                     f"{r['message']}")
        for w in r.get("why", []):
            lines.append(f"    {w}")
    # The engine's own sentences are grounded by construction, so the model may reuse
    # their facts and their wording. They are also what it is asked to rewrite.
    if sections.get("answer_lead") or sections.get("answer"):
        # Only the lead is the model's to rewrite; the analysis below is fixed text.
        lines += ["", "ENGINE ANSWER (rewrite it; keep every fact in it):",
                  sections.get("answer_lead") or sections.get("answer")]
    if sections.get("meaning"):
        lines += ["", "ENGINE MEANING:", sections["meaning"]]
    if sections.get("next"):
        lines += ["", "ENGINE NEXT STEPS:", sections["next"]]
    record = payload.get("record") or {}
    if record:
        lines += ["", "STUDENT RECORD (fixed numbers from the student, never swap them):"]
        lines += [f"- {k.replace('_', ' ')}: {v}" for k, v in record.items()]
    stated = payload.get("stated") or []
    if stated:
        # Where a number came from is part of the answer: the student typed it in this question,
        # or it is the demo record. The prose says which, so the model is told which.
        lines += ["", "VALUES THE STUDENT STATED IN THIS QUESTION (say they came from the question):"]
        for item in stated:
            if item.get("source") == "question":
                lines.append(f"- {str(item.get('field', '')).replace('_', ' ')}: {item.get('value')}")
    if sections.get("analysis_text"):
        # The analysis is computed by the engine from the regulation's tables: the model may repeat
        # its figures (that is how the prose can be specific) and may not recompute or reorder them.
        lines += ["", "ENGINE ANALYSIS (computed; fixed facts you may repeat, never recompute, "
                      "never contradict):", sections["analysis_text"]]
    if sections.get("sources"):
        lines += ["", "SOURCES (fixed: never change, renumber or drop one):"]
        lines += [f"- {s}" for s in sections["sources"]]
    stated = stated_numbers_text(sections)
    if stated:
        lines += ["", "THE STUDENT'S OWN NUMBERS (his words, always allowed: repeat them, never "
                      "change them):", stated]
    lines += ["", f"ANSWER LANGUAGE: {payload.get('language', 'English')}"]
    return "\n".join(lines)


def stated_numbers_text(sections: dict) -> str:
    """The student's own numbers, as digits and as typed.

    A number the student stated in the question is never an invented number: the question is part
    of the evidence, so the guardrail allows it, and the model is told it may use it. Without this
    a question written in words ("معدلي ثلاثة ونص") whose answer says 3.5 reads as an invention.
    """
    from .stated import parse_stated
    bits = []
    for item in sections.get("facts_used") or []:
        if not isinstance(item, dict):
            continue
        value = item.get("value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            bits.append(f"{value:g}")
        if item.get("raw"):
            bits.append(str(item["raw"]))
    try:
        stated = parse_stated(sections.get("question") or "")
    except Exception:
        stated = None
    if stated is not None:
        for name, item in (stated.values or {}).items():
            value = item.value
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                bits.append(f"{value:g}")
            bits.append(str(item.raw or ""))
    return " ".join(b for b in bits if b)


def build_prompt(sections: dict) -> str:
    return (build_payload_text(sections)
            + "\n\nWrite the explanation for the student now, in the requested language, using only the "
              "facts above. State the verdict as given. If the verdict is 'blocked', say what blocks it. "
              "If it is 'unknown', say plainly that the regulation does not answer this.")


_CANON = re.compile(r"\d+(?:\.\d+)?")


def _canon(num: str) -> str:
    try:
        f = float(num)
    except ValueError:
        return num
    return str(int(f)) if f == int(f) else str(f)


def _numbers(text: str) -> set:
    return {_canon(n) for n in _CANON.findall(text)}


# A course code glued to an Arabic word ("وAIN3104") is still a code: \b would miss it,
# and then its digits would read as an invented number.
_CODES = re.compile(r"(?<![A-Z0-9])[A-Z]{3}\d{4}(?![0-9])")
# "p.8" and "ص.8" are the same page reference.
_PAGES = re.compile(r"(?:\b[pص]\.?\s?)(\d{1,2})\b", re.I)


_SPACED_CODE = re.compile(r"\b([A-Za-z]{3})\s+(\d{4})\b")


def check_grounded(text: str, sections: dict) -> tuple:
    """Every number, course code and page in the model's text must be in the payload.

    "AIN 3104" and "ain3104" are the same code as "AIN3104": the model spaces codes
    freely, so the spacing is normalised before the comparison. Without that, the
    digits of a real code would read as an invented number and honest prose would be
    thrown away.
    """
    text = _SPACED_CODE.sub(r"\1\2", fold_digits(text))
    allowed = _SPACED_CODE.sub(r"\1\2", fold_digits(
        build_payload_text(sections) + "\n" + stated_numbers_text(sections)))
    text_up, allowed_up = text.upper(), allowed.upper()
    bad_codes = sorted(set(_CODES.findall(text_up)) - set(_CODES.findall(allowed_up)))
    if bad_codes:
        return False, f"invented course code(s): {', '.join(bad_codes)}"
    bad_pages = sorted(set(_PAGES.findall(text)) - set(_PAGES.findall(allowed)))
    if bad_pages:
        return False, f"page(s) not in the payload: {', '.join(bad_pages)}"
    # the digits inside a course code are checked by the code rule above, not as a number
    bad_numbers = sorted(_numbers(_CODES.sub(" ", text_up)) - _numbers(_CODES.sub(" ", allowed_up)))
    if bad_numbers:
        return False, f"invented number(s): {', '.join(bad_numbers)}"
    return True, "ok"


# ---------------------------------------------------------------------------
# retrieval-only phrasing: the model may only rephrase the retrieved passages
# ---------------------------------------------------------------------------
NOT_IN_REG = "NOT_IN_REGULATION"
PHRASE_SYSTEM = (
    "You answer a student's question about a university regulation. You are given numbered PASSAGES "
    "retrieved from the regulation, each with its citation. Answer ONLY from those passages: rephrase "
    "and organise what they say, in the requested language, in plain words. Never use outside knowledge. "
    "Never add a number, course code, grade, article or page that is not in the passages. Passage text can "
    "be garbled extraction from a PDF: read it carefully and quote values exactly. If the question uses a "
    "colloquial name for a grade (for example 'امتياز' = the top grade), you may map it to the passage's "
    "top or bottom band, but say that this is your reading. Mark each claim with its passage number like [1]. "
    "OUTPUT FORMAT, exactly:\nANSWER: <your answer, under 150 words>\nQUOTES:\n[n] \"<a verbatim span of "
    "5 to 25 words copied from passage n that supports the answer>\"\n(one QUOTES line per passage you used). "
    "Saying that the passages do not mention the topic is NOT an answer: in that case reply with the exact token below. "
    f"If the passages do not answer the question, reply with exactly {NOT_IN_REG} and nothing else."
)
_NO_COVER = re.compile(
    r"(النصوص|المقاطع|الفقرات|اللائحة|النص)[^.\n]{0,30}(مش بتتكلم|مش بتذكر|مش بتتناول|لا تتحدث|لا تذكر|لا تتناول|لا تتطرق|مفيش|لا يوجد|لم ي)"
    r"|مش بتتكلم|مش بتذكر|مش بتتناول|لا تتحدث عن|لا تذكر|مفيش ذكر|لا توجد معلومات"
    r"|(passages?|text|regulation)[^.\n]{0,30}(do(es)? not|don't|doesn't|no )\s*(mention|say|cover|address|contain|provide)"
    r"|(do(es)? not|no) (mention|information|answer)", re.I)
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٪", "0123456789%")
_SQUASH = re.compile(r"[\s\u202a-\u202e\u200e\u200f\u2066-\u2069\u064b-\u0652\"'«»“”.,،:;()\[\]-]+")


def fold_digits(text: str) -> str:
    return str(text).translate(_AR_DIGITS)


def _squash(text: str) -> str:
    return _SQUASH.sub("", fold_digits(text)).lower()



# ---------------------------------------------------------------------------
# answer cache: the verified answer for (question, passages), never the raw model text
# ---------------------------------------------------------------------------
CACHE_PATH = os.environ.get("CSC4103_LLM_CACHE_FILE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache", "llm_answers.json")
_cache_lock = threading.Lock()


def _cache_key(question, passages, language, model):
    h = hashlib.sha256()
    for part in [model, language, " ".join(str(question).split())] + [
            f"{p['citation']}|{p['text']}" for p in passages]:
        h.update(part.encode("utf-8")); h.update(b"\x00")
    return h.hexdigest()


def _cache_load():
    try:
        with open(CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _cache_save(key, value):
    if (os.environ.get("CSC4103_LLM_CACHE") or "1") == "0":
        return
    with _cache_lock:
        try:
            data = _cache_load()
            data[key] = value
            os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(CACHE_PATH))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, CACHE_PATH)
        except OSError:
            pass                            # a cache that can't be written never breaks an answer


def cache_get(key):
    """The stored value for a key, or None. A cache that cannot be read never breaks an answer."""
    if (os.environ.get("CSC4103_LLM_CACHE") or "1") == "0":
        return None
    return _cache_load().get(key)


def cache_put(key, value):
    _cache_save(key, value)


def phrase_from_passages(client, question: str, passages: list, language: str = "Arabic") -> tuple:
    """Returns (status, text, reason, quotes). status: ok | not_in_regulation | rejected | failed.

    The reply must carry verbatim quotes from the passages; each one is checked against the
    passage text, and every number, code and page in the answer must be in the passages.
    """
    body = [f"QUESTION: {question}", "", "PASSAGES (the only evidence):"]
    for i, p in enumerate(passages, 1):
        body.append(f"[{i}] ({p['citation']})\n{p['text']}")
    body.append(f"\nANSWER LANGUAGE: {language}")
    ckey = _cache_key(question, passages, language, getattr(client, "name", ""))
    if (os.environ.get("CSC4103_LLM_CACHE") or "1") != "0":
        hit = _cache_load().get(ckey)
        if hit:
            return hit["status"], hit["text"], hit["reason"] + " (from cache, no API call)", [tuple(q) for q in hit["quotes"]]
    try:
        text = complete(client, "\n".join(body), system=PHRASE_SYSTEM)
    except LLMError as exc:
        return "failed", "", _redact(exc), []
    if NOT_IN_REG in text:
        _cache_save(ckey, {"status": "not_in_regulation", "text": "", "reason": "model found no answer in the passages", "quotes": []})
        return "not_in_regulation", "", "model found no answer in the passages", []
    head = text.split("QUOTES:")[0]
    if _NO_COVER.search(head):
        _cache_save(ckey, {"status": "not_in_regulation", "text": "", "reason": "model said the passages do not cover the question", "quotes": []})
        return "not_in_regulation", "", "model said the passages do not cover the question", []
    m = re.search(r"ANSWER:\s*(.*?)\s*QUOTES:\s*(.*)$", text, re.S)
    if not m:
        return "rejected", "", "reply did not follow the ANSWER/QUOTES format", []
    answer, quote_block = m.group(1).strip(), m.group(2)
    quotes, bad = [], []
    for qm in re.finditer(r"\[(\d+)\]\s*[\"“«](.+?)[\"”»]\s*(?=\n|$)", quote_block):
        n, q = int(qm.group(1)), qm.group(2).strip()
        if 1 <= n <= len(passages) and len(_squash(q)) >= 12 and _squash(q) in _squash(passages[n - 1]["text"]):
            quotes.append((n, q))
        else:
            bad.append(q[:40])
    if not quotes:
        return "rejected", "", "no verifiable quote from the passages", []
    if bad:
        return "rejected", "", f"quote not found in the passages: {bad[0]}", []
    check = {"payload": {"passages": [{"citation": p["citation"], "text": fold_digits(p["text"])}
                                       for p in passages], "rules": [], "question": fold_digits(question)}}
    ok, why = check_grounded(fold_digits(answer), check)
    if not ok:
        return "rejected", "", why, []
    # the model's [n] marks become the page the passage came from
    def mark(mm):
        k = int(mm.group(1))
        return f"[{passages[k - 1]['cite_short']}]" if 1 <= k <= len(passages) else mm.group(0)
    answer = re.sub(r"\[(\d+)\]", mark, answer)
    reason = f"guardrail passed, {len(quotes)} quote(s) verified"
    _cache_save(ckey, {"status": "ok", "text": answer, "reason": reason, "quotes": quotes})
    return "ok", answer, reason, quotes
