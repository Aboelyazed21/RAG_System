/* shared state, labels and formatting */
const VERDICT = {
  answer:  { ar: 'إجابة',   cls: 'ok',   long: 'إجابة موثّقة' },
  blocked: { ar: 'ممنوع',   cls: 'bad',  long: 'القواعد منعت الإجابة' },
  unknown: { ar: 'مش عارف', cls: 'warn', long: 'مفيش دليل كافي' },
  invalid: { ar: 'قيمة مرفوضة', cls: 'bad', long: 'الرقم ده بره مقياس اللائحة' },
  clarify: { ar: 'ناقص رقم', cls: 'warn', long: 'السؤال محتاج قيمة واحدة' },
  general: { ar: 'إجابة عامة', cls: 'warn', long: 'من الموديل مش من اللائحة · مش حجة في قرار أكاديمي' },
};
const INTENT = {
  prereq: 'متطلبات سابقة', unlocks: 'بيفتح إيه', chain: 'سلسلة المتطلبات', load: 'العبء الدراسي',
  probation: 'إنذار أكاديمي', field_training: 'تدريب ميداني', project: 'مشروع التخرج',
  graduation: 'التخرج', dismissal: 'الفصل من الكلية', level: 'المستوى', attendance: 'الحضور',
  code: 'نظام الكود', passing: 'النجاح والرسوب', general: 'سؤال عام',
  classification: 'التقدير العام', input: 'فحص المدخلات',
};
const STATUS = {
  pass: { ar: 'اتحقق', cls: 'ok' },
  fail: { ar: 'اتكسر', cls: 'bad' },
  warn: { ar: 'تحذير', cls: 'warn' },
  info: { ar: 'معلومة', cls: 'neutral' },
  unknown: { ar: 'مش معروف', cls: 'neutral' },
};
const ARD = '٠١٢٣٤٥٦٧٨٩';
const AR = (v) => String(v).replace(/\d/g, (d) => ARD[+d]);
const ar = (v, d = 0) => AR(Number(v || 0).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }));
const pctAr = (v) => AR(Math.round(v * 100)) + '٪';
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

const state = { boot: null, turns: [], dock: null, answers: new Map(), graph: null, view: 'chat' };

async function api(path, body) {
  const res = await fetch(path, body ? {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
  } : undefined);
  if (!res.ok) throw new Error((await res.text()).slice(0, 300) || res.statusText);
  return res.json();
}

/* "p.8, Article 9(5)" -> {page:8, kind:'article', article:'9(5)', clause:'5'}
   The full article key is kept: Article 16 has three sub-articles (16(1) p.13, 16(3) p.14,
   16(5) p.14) and the evidence panel has to open the one the rule cited, not the first of them. */
function parseSource(s) {
  let m = String(s).match(/^p\.(\d+),\s*Article\s*([0-9()]+)/i);
  if (m) return { raw: s, page: +m[1], kind: 'article', article: m[2], clause: (m[2].match(/\((\d+)\)/) || [])[1] || null };
  m = String(s).match(/^p\.(\d+),\s*course\s*([A-Z]{3}\d{4})/i);
  if (m) return { raw: s, page: +m[1], kind: 'course', code: m[2] };
  m = String(s).match(/^p\.(\d+)/i);
  if (m) return { raw: s, page: +m[1], kind: 'page' };
  return { raw: s, kind: 'other' };
}
function sourceLabel(src) {
  if (src.kind === 'article') return `مادة ${AR(src.article)}`;
  if (src.kind === 'course') {
    const t = state.boot && state.boot.titles[src.code];
    return `${src.code}${t ? ' · ' + t.ar : ''}`;
  }
  return 'صفحة من اللائحة';
}
/* split an article body into numbered clauses, mark the cited one */
function articleClauses(text, clause) {
  return String(text).split(/(?<=[.؟])\s+(?=\d+\.\s)/).map((p) => {
    const m = p.match(/^(\d+)\.\s/);
    return { num: m ? m[1] : null, text: p.replace(/^\d+\.\s*/, ''), hit: !!(clause && m && String(m[1]) === String(clause)) };
  });
}
/* engine text -> a readable block: a lead line, numbered section titles, paragraphs, lists.
   The engine hard-wraps long sentences, so a line that does not end a sentence is joined onto
   the paragraph before it; nothing is added, removed or reordered. */
function txt(t, opts) {
  const lead = !!(opts && opts.lead);
  const out = [];
  let cur = null;        // the paragraph being built
  let ul = null;         // open bullet list
  let first = true;
  const closeP = () => {
    if (!cur) return;
    out.push(`<p${first && lead ? ' class="lead"' : ''}>${cur.html.join(' ')}</p>`);
    first = false;
    cur = null;
  };
  const closeUl = () => { if (ul) { out.push(`<ul>${ul}</ul>`); ul = null; } };
  String(t || '').split('\n').forEach((line) => {
    const s = line.trim();
    if (!s) { closeP(); closeUl(); return; }
    if (/^[-•]\s+/.test(s)) { closeP(); ul = (ul || '') + `<li>${esc(s.replace(/^[-•]\s+/, ''))}</li>`; return; }
    closeUl();
    /* "1. إزاي القواعد بتشتغل" is a section title; "1. سجّل ... ." is a numbered sentence */
    if (/^\d{1,2}[.)]\s+\S/.test(s) && s.length <= 72 && !/[.؟!]$/.test(s)) {
      closeP(); out.push(`<p class="sub">${esc(s)}</p>`); return;
    }
    if (cur && !/[.؟!:؛؟"”]$/.test(cur.raw.trim())) { cur.raw += ' ' + s; cur.html.push(esc(s)); return; }
    closeP();
    cur = { raw: s, html: [esc(s)] };
  });
  closeP(); closeUl();
  return out.join('');
}

/* the mascot: one inline SVG, animated in CSS only (see .mascot in app.css) */
function mascotSvg() {
  return `<svg class="bot" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
    <defs>
      <radialGradient id="botGlow">
        <stop offset="0" stop-color="#5B7BFF" stop-opacity=".75"/>
        <stop offset=".55" stop-color="#2F4BD0" stop-opacity=".35"/>
        <stop offset="1" stop-color="#1B2E86" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="botHead" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#C9D3F2"/>
      </linearGradient>
      <linearGradient id="botVisor" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#1A2340"/><stop offset="1" stop-color="#0B1226"/>
      </linearGradient>
    </defs>
    <circle class="bot-glow" cx="24" cy="26" r="21" fill="url(#botGlow)"/>
    <g class="bot-body">
      <ellipse cx="24" cy="38" rx="11.5" ry="4.6" fill="#243050" opacity=".75"/>
      <rect x="12" y="12.5" width="24" height="20" rx="9" fill="url(#botHead)"/>
      <rect x="15" y="17.6" width="18" height="11.4" rx="5.7" fill="url(#botVisor)"/>
      <g class="bot-eyes" fill="#8FB0FF">
        <rect class="eye" x="18.5" y="21.5" width="3.3" height="4.2" rx="1.65"/>
        <rect class="eye" x="26.2" y="21.5" width="3.3" height="4.2" rx="1.65"/>
      </g>
      <path d="M24 12.6V8.6" stroke="#C9D3F2" stroke-width="1.6" stroke-linecap="round"/>
      <circle class="bot-antenna" cx="24" cy="7" r="1.9" fill="#7E96E8"/>
    </g>
  </svg>`;
}
