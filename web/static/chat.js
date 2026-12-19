/* chat view: thread, composer, evidence dock */

function recStrip() {
  const r = state.boot.record, s = state.boot.stats;
  return `
    <div class="who"><b>سجل الطالب</b><span class="sample">سجل تجريبي</span>
      <span class="line2">${esc(r.programme_ar)} · المستوى ${ar(r.level)} ·
        ${ar(r.passed.length)} مقرر ناجح · ${ar(s.courses)} في الكتالوج · ${ar(s.chunks)} مقتطف</span></div>
    <div class="facts">
      <div class="f"><b>${ar(r.cgpa, 2)}</b><span>CGPA</span></div>
      <div class="f"><b>${ar(r.credits_passed)}<span class="of">/${ar(r.total_credits)}</span></b><span>ساعة مجتازة</span></div>
      <div class="f"><b>${ar(r.registered_hours)}</b><span>ساعة مسجلة</span></div>
      <div class="f"><b>${ar(r.attendance)}٪</b><span>حضور</span></div>
    </div>`;
}

function emptyState() {
  const sugs = state.boot.suggested.map((s) => `
    <button class="sug" data-q="${esc(s.q)}">
      <span class="ic">${icon(s.icon, 15)}</span>
      <span class="txt"><span class="q">${esc(s.q)}</span><span class="h">${esc(s.hint)}</span></span>
    </button>`).join('');
  return `<div class="empty">
    <div class="empty-hero">
      <span class="mascot lg" aria-hidden="true">${mascotSvg()}</span>
      <h1>اسأل عن لائحة AIDM، والجواب مع مصدره</h1>
      <p>كل جواب بيطلع من قواعد اللائحة ومقتطفاتها: القاعدة اللي اتحققت، المادة وصفحتها، والنص اللي القرار اتبنى عليه.
         لو القواعد منعت الإجابة، بيقولك ليه وامتى ينفع.</p>
    </div>
    <div class="sugs">${sugs}</div>
    <div class="note">المحرك: ${ar(state.boot.stats.rules)} قاعدة · ${ar(state.boot.stats.chunks)} مقتطف من
      ${ar(state.boot.stats.articles)} مادة · ${ar(state.boot.stats.courses)} مقرر و${ar(state.boot.stats.edges)} علاقة متطلبات.
      السجل المعروض تجريبي، والمصادر من ملف اللائحة نفسه.</div>
  </div>`;
}

function stepsHtml(now) {
  const steps = ['تحليل السؤال', 'قواعد اللائحة', 'الاسترجاع من اللائحة'];
  return `<div class="steps">${steps.map((s, i) => `
    <div class="step ${i < now ? 'done' : i === now ? 'now' : ''}">
      <span class="dot">${i < now ? icon('check', 9) : '<i></i>'}</span>${s}
      ${i < now ? '<span class="lbl" style="margin-inline-start:auto">تم</span>' : ''}
    </div>`).join('')}
    <div class="skel" style="width:88%"></div><div class="skel" style="width:64%"></div></div>`;
}

/* the values the answer used, and whether each one came from the question or the demo record */
function factStrip(a) {
  const lines = a.fact_lines || [];
  if (!lines.length) return '';
  const fromQuestion = (a.facts_used || []).some((f) => f.source === 'question');
  const rows = lines.map((l, k) => {
    const body = String(l).replace(/^-\s*/, '');
    const at = body.lastIndexOf(':');
    const label = at > 0 ? body.slice(0, at) : body;
    const src = at > 0 ? body.slice(at + 1).trim() : '';
    const q = (a.facts_used[k] || {}).source === 'question';
    return `<div class="fl${q ? ' q' : ''}"><span>${esc(label)}</span>${src ? `<span class="src">${esc(src)}</span>` : ''}</div>`;
  }).join('');
  return `<div class="facts-used">
    <div class="cap">${icon('check', 12)} القيم اللي اتستخدمت${fromQuestion ? ' · جزء منها من سؤالك' : ''}</div>
    ${rows}
  </div>`;
}

function turnHtml(t, i) {
  const q = `<div class="ask">${esc(t.q)}</div>`;
  if (!t.ans) {
    return `<div class="turn">${q}<div class="ans streaming">
      <div class="a-head"><span class="vtag warn">بيحسب</span><span class="vlong">بيقرا السؤال ويشغّل القواعد</span></div>
      ${stepsHtml(t.step || 0)}</div></div>`;
  }
  if (t.err) {
    return `<div class="turn">${q}<div class="ans blocked">
      <div class="a-head"><span class="vtag bad">خطأ</span></div>
      <div class="a-body"><p>${esc(t.err)}</p></div></div></div>`;
  }
  if (t.streaming && t.partial) {
    return `<div class="turn">${q}<div class="ans streaming">
      <div class="a-head"><span class="vtag warn">يكتب</span><span class="vlong">بيوصل النص وهو بيتكتب</span></div>
      <div class="a-body">${txt(t.partial)}</div></div></div>`;
  }
  const a = t.ans, v = VERDICT[a.verdict] || VERDICT.unknown;
  const rel = a.rules.filter((r) => r.relevant);
  const blocker = rel.find((r) => r.blocks);
  const shown = a.sources.slice(0, 4);
  const cites = shown.map((s, k) => {
    const src = parseSource(s);
    return `<button class="cite" data-i="${i}" data-k="${k}">
      <span class="n">${ar(k + 1)}</span>
      <span class="t">${esc(sourceLabel(src))}</span>
      <span class="pg">ص ${ar(src.page)}</span></button>`;
  }).join('');
  const more = a.sources.length > 4
    ? `<button class="cite more" data-i="${i}" data-k="4">+${ar(a.sources.length - 4)} مصادر تانية</button>`
    : '';
  return `<div class="turn">${q}
    <div class="ans ${a.verdict}">
      <div class="a-head">
        <span class="vtag ${v.cls}">${v.ar}</span><span class="vlong">${v.long}</span>
        <span class="tag">${INTENT[a.intent] || a.intent}</span>
        ${a.mode === 'retrieval' ? '<span class="chip amber">من الاسترجاع مش من قاعدة</span>' : ''}
        <span class="lbl">${ar(rel.length)} قاعدة مؤثرة · ${ar(a.ms)} م.ث</span>
      </div>
      <div class="a-body">${txt(a.answer, { lead: true })}</div>
      ${a.general_handover ? `<div class="handover">${icon('info', 13)}<span>السؤال ده بيتعلق بلائحتك، فاتجاوب في وضع اللائحة بالأرقام والمراجع.</span></div>` : ''}
      ${factStrip(a)}
      ${a.next ? `<div class="next"><span class="ar">${icon('arrowL', 14)}</span>
        <div><b>الخطوة التالية</b>${txt(a.next.replace(/^-\s*/, ''))}</div></div>` : ''}
      ${a.general ? `<div class="gennote">${icon('info', 13)}<span>إجابة عامة من الموديل: مش من لائحة الكلية، ومش حجة في قرار أكاديمي. للحكم على موقفك استخدم وضع اللائحة.</span></div>` : ''}
      ${a.sources.length ? `<div class="cites"><div class="cap">المصادر <span class="n">· ${ar(a.sources.length)}</span></div>${cites}${more}</div>` : ''}
      <div class="a-foot">
        <div class="meta">
          ${blocker ? `<span class="chip red">قاعدة مانعة ${blocker.id}</span>` : ''}
          <span>${ar(a.hits.length)} مقتطف مسترجع · BM25</span><span class="sep"></span>
          <span class="lat">${esc(a.generated_by)}</span>
        </div>
        <div class="acts">
          <button class="why" data-why="${i}">${icon('route', 13)} ليه؟</button>
          <button class="pdf" data-pdf="${i}" title="نزّل الإجابة PDF">${icon('doc', 13)} PDF</button>
          <button class="copy" data-copy="${i}" title="انسخ الإجابة">نسخ</button>
          ${i === state.turns.length - 1 ? `<button class="regen" data-regen="${i}" title="اسأل تاني">${icon('spark', 13)} تاني</button>` : ''}
        </div>
      </div>
      <div class="mbadge">${a.generated_by === 'model' ? 'صاغه موديل لغوي' : 'قوالب المحرك'} · ${esc(a.generated_note)}</div>
    </div></div>`;
}

async function exportPdf(i) {
  const t = state.turns[i];
  if (!t || !t.ans) return;
  const btn = document.querySelector(`[data-pdf="${i}"]`);
  if (btn) { btn.disabled = true; btn.classList.add('busy'); }
  try {
    const res = await fetch('/api/export', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ answer_id: t.ans.id, payload: t.ans }),
    });
    if (!res.ok) throw new Error((await res.text()).slice(0, 200) || res.statusText);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `csc4103-${t.ans.id || 'answer'}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  } catch (err) {
    alert('مش قدرت أعمل الـPDF: ' + err.message);
  } finally {
    if (btn) { btn.disabled = false; btn.classList.remove('busy'); }
  }
}

function renderThread(scroll = true) {
  const thread = document.getElementById('thread');
  if (!thread) return;
  thread.innerHTML = state.turns.length ? state.turns.map(turnHtml).join('') : emptyState();
  thread.querySelectorAll('.sug').forEach((b) => b.onclick = () => fillInput(b.dataset.q, true));
  thread.querySelectorAll('.cite').forEach((b) => b.onclick = () => {
    const t = state.turns[+b.dataset.i];
    openDock(t.ans, +b.dataset.k);
  });
  thread.querySelectorAll('.why').forEach((b) => b.onclick = () => {
    const t = state.turns[+b.dataset.why];
    location.hash = '#/why/' + t.ans.id;
  });
  thread.querySelectorAll('.pdf').forEach((b) => b.onclick = () => exportPdf(+b.dataset.pdf));
  thread.querySelectorAll('.copy').forEach((b) => b.onclick = () => copyAnswer(+b.dataset.copy, b));
  thread.querySelectorAll('.regen').forEach((b) => b.onclick = () => regenerate(+b.dataset.regen));
  if (scroll) thread.scrollTop = thread.scrollHeight;
}

function copyAnswer(i, btn) {
  const t = state.turns[i];
  if (!t || !t.ans) return;
  const a = t.ans;
  const text = [a.answer, a.meaning, a.next ? 'الخطوة التالية: ' + a.next : '',
                'المصادر: ' + a.sources.join(' · ')].filter(Boolean).join('\n\n');
  const done = () => { if (btn) { btn.textContent = 'اتنسخ'; setTimeout(() => { btn.textContent = 'نسخ'; }, 1400); } };
  if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, done);
  else done();
}

function regenerate(i) {
  const t = state.turns[i];
  if (!t) return;
  state.turns = state.turns.slice(0, i);
  ask(t.q);
}

function fillInput(q, focus) {
  const el = document.getElementById('q');
  if (!el) return;
  el.value = q;
  el.dispatchEvent(new Event('input'));
  if (focus) el.focus();
}

/* ---------- history: local only, in this browser ---------- */
const HIST_KEY = 'csc4103.history.v1';

function histLoad() {
  try { return JSON.parse(localStorage.getItem(HIST_KEY)) || []; } catch (e) { return []; }
}

function histSave(list) {
  try { localStorage.setItem(HIST_KEY, JSON.stringify(list.slice(0, 30))); } catch (e) { /* full */ }
}

function histTitle(item) {
  const q = (item.turns[0] && item.turns[0].q) || 'محادثة';
  return q.length > 46 ? q.slice(0, 46) + '…' : q;
}

function histUpsert() {
  if (!state.turns.length) return;
  const list = histLoad();
  const id = state.histId || ('h' + Date.now().toString(36));
  state.histId = id;
  const entry = { id, ts: Date.now(), turns: state.turns };
  const at = list.findIndex((x) => x.id === id);
  if (at >= 0) list[at] = entry; else list.unshift(entry);
  histSave(list);
  histRender();
}

function histDelete(id) {
  histSave(histLoad().filter((x) => x.id !== id));
  if (state.histId === id) { state.histId = null; state.turns = []; renderThread(); }
  histRender();
}

function histOpen(id) {
  const item = histLoad().find((x) => x.id === id);
  if (!item) return;
  state.histId = id;
  state.turns = item.turns;
  state.turns.forEach((t) => { if (t.ans && t.ans.id) state.answers.set(t.ans.id, t.ans); });
  const last = [...state.turns].reverse().find((t) => t.ans);
  if (last) { state.lastAnswer = last.ans.id; state.dock = { id: last.ans.id, k: 0 }; renderDock(); }
  renderThread();
  histRender();
  if (window.innerWidth <= 1100) histToggle(false);
}

function histNew() {
  state.histId = null;
  state.turns = [];
  state.lastAnswer = null;
  state.dock = null;
  renderThread();
  histRender();
  const q = document.getElementById('q');
  if (q) q.focus();
}

function histRender() {
  const box = document.getElementById('hist-list');
  if (!box) return;
  const list = histLoad();
  box.innerHTML = list.length ? list.map((item) => {
    const n = item.turns.filter((t) => t.ans).length;
    const when = new Date(item.ts).toLocaleDateString('ar-EG', { day: 'numeric', month: 'short' });
    return `<button class="hist-item${item.id === state.histId ? ' on' : ''}" data-hist="${esc(item.id)}">
      <span class="hq">${esc(histTitle(item))}</span>
      <span class="hm"><span>${AR(n)} سؤال</span><span>${esc(when)}</span>
        <button class="hdel" data-del="${esc(item.id)}" title="امسح المحادثة">×</button></span></button>`;
  }).join('') : '<div class="hist-empty">مفيش محادثات محفوظة لسه. أول سؤال هيتحفظ هنا.</div>';
}

function histToggle(on) {
  const el = document.getElementById('hist');
  if (!el) return;
  el.classList.toggle('open', on === undefined ? !el.classList.contains('open') : !!on);
}

let seq = 0;
async function ask(q) {
  q = (q || '').trim();
  if (!q) return;
  const turn = { q, ans: null, step: 0, partial: '', streaming: true };
  state.turns.push(turn);
  renderThread();
  const timer = setInterval(() => {
    if (turn.step < 2 && !turn.partial) { turn.step += 1; renderThread(false); }
  }, 420);
  const body = { question: q, record: state.boot.record, mode: state.mode || 'advisor' };
  const useStream = !new URLSearchParams(location.search).has('nostream');
  try {
    turn.ans = useStream ? await streamAsk(body, turn) : await api('/api/ask', body);
    state.answers.set(turn.ans.id, turn.ans);
    state.lastAnswer = turn.ans.id;
    state.lastAnswerAt = Date.now();     // the robot waits until the student is done reading
  } catch (e) {
    // the stream is a nicety: the plain request is the answer of record
    try {
      turn.ans = await api('/api/ask', body);
      state.answers.set(turn.ans.id, turn.ans);
      state.lastAnswer = turn.ans.id;
    } catch (e2) {
      turn.err = e2.message || e.message || 'تعذّر الوصول للمحرك';
    }
  }
  clearInterval(timer);
  turn.streaming = false;
  turn.partial = '';
  renderThread();
  if (turn.ans) histUpsert();
  if (turn.ans) {
    state.dock = { id: turn.ans.id, k: 0 };
    renderDock();
  }
}

/* Read the answer as it arrives: meta, then text pieces, then the finished payload.
   Any failure throws, and ask() falls back to the plain request. */
async function streamAsk(body, turn) {
  const res = await fetch('/api/ask/stream', {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
  });
  if (!res.ok || !res.body) throw new Error('stream unavailable');
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '', done = null;
  for (;;) {
    const { value, done: finished } = await reader.read();
    if (finished) break;
    buffer += decoder.decode(value, { stream: true });
    let at;
    while ((at = buffer.indexOf('\n\n')) >= 0) {
      const frame = buffer.slice(0, at);
      buffer = buffer.slice(at + 2);
      const event = (/^event: (.+)$/m.exec(frame) || [])[1];
      const data = (/^data: ([\s\S]*)$/m.exec(frame) || [])[1];
      if (!data) continue;
      let obj;
      try { obj = JSON.parse(data); } catch (e) { continue; }
      if (event === 'chunk') {
        turn.partial = (turn.partial || '') + (turn.partial ? ' ' : '') + obj.text;
        renderThread(false);
      } else if (event === 'done') {
        done = obj;
      } else if (event === 'error') {
        throw new Error(obj.detail || 'stream error');
      }
    }
  }
  if (!done) throw new Error('stream ended early');
  return done;
}

/* ---------- the evidence dock: the cited text first, the scanned page under it ---------- */
function dockBodyHtml(a, k) {
  const s = a.sources[k];
  if (!s) return `<div class="dock-empty">${icon('file', 22)}<div>مفيش مصادر للسؤال ده:
      الإجابة مش مبنية على نص من اللائحة.</div></div>`;
  const src = parseSource(s);
  const art = src.kind === 'article'
    ? state.boot.articles.find((x) => String(x.article) === src.article)
      || state.boot.articles.find((x) => String(x.article).split('(')[0] === String(src.article).split('(')[0])
    : null;
  const course = src.kind === 'course' ? state.boot.titles[src.code] : null;
  const img = art ? `/img/article/${encodeURIComponent(art.article)}.png` : `/img/page/${src.page}.png`;

  let head = `<div class="ev-meta">
    <span class="chip mint">ص ${ar(src.page)}</span>
    ${art ? `<span class="chip">مادة ${AR(art.article)}</span>` : ''}
    ${src.clause ? `<span class="chip">بند ${AR(src.clause)}</span>` : ''}
    ${course ? `<span class="chip lat">${esc(src.code)}</span>` : ''}
  </div>`;

  let text = '';
  if (art) {
    const cl = articleClauses(art.text_ar, src.clause);
    const only = src.clause ? cl.filter((c) => c.hit) : cl;
    const shown = only.length ? only : cl;
    text = `<div class="ev-sec">
      <h5>${icon('quote', 12)} ${src.clause ? 'البند اللي القاعدة استندت عليه' : 'نص المادة'}</h5>
      <div class="ev-cl">
        <div class="ev-cl-b">${shown.map((c) => `<p class="${c.hit ? 'hit' : ''}">${c.num ? `<span class="cn">${AR(c.num)}</span>` : ''}${esc(c.text)}</p>`).join('')}</div>
        <div class="ev-cl-f"><span class="raw">${esc(src.raw)}</span>
          <a href="/regulation.pdf#page=${src.page}" target="_blank" rel="noopener">${icon('external', 11)} افتح في PDF</a></div>
      </div></div>`;
  } else if (course) {
    text = `<div class="ev-sec">
      <h5>${icon('layers', 12)} بطاقة المقرر</h5>
      <div class="ev-cl"><div class="ev-cl-b">
        <div class="ev-meta" style="margin-bottom:10px">
          <span class="chip lat">${esc(src.code)}</span><span class="chip">${esc(course.ar)}</span></div>
        <div class="kv">
          <div class="k">الساعات</div><div class="v num">${AR(course.credits || 0)}</div>
          <div class="k">المستوى / الفصل</div><div class="v num">${AR(course.level || '')} · ${AR(course.semester || '')}</div>
          <div class="k">الصفحة</div><div class="v num">${AR(course.page || src.page)}</div>
        </div></div></div></div>`;
  }

  const top = a.hits.length ? a.hits[0].score || 1 : 1;
  const hits = `<div class="ev-sec">
    <h5>${icon('search', 12)} المقتطفات المسترجعة · BM25</h5>
    <div class="hits">${a.hits.map((h) => `
      <div class="hitrow"><span class="h-t">ص ${ar(h.page)} · ${esc(h.title || h.kind)}</span>
        <span class="h-s">${ar(h.score, 1)}</span>
        <span class="bar"><i style="width:${Math.round((h.score / top) * 100)}%"></i></span></div>`).join('')}</div>
  </div>`;

  const note = `<div class="ev-sec">
    <h5>${icon('info', 12)} مسار الشرح</h5>
    <div class="lbl" style="line-height:1.9">كاتب النص: ${a.generated_by === 'model' ? 'موديل لغوي' : 'قوالب المحرك'}<br>
      ${esc(a.generated_note)}<br>قصد السؤال: ${INTENT[a.intent] || a.intent} <span class="lat">(${a.intent})</span></div>
  </div>`;

  const scan = `<div class="ev-sec">
    <h5>${icon('book', 12)} صورة الصفحة من ملف اللائحة</h5>
    <div class="doc"><a href="/regulation.pdf#page=${src.page}" target="_blank" rel="noopener">
      <img src="${img}" alt="صفحة ${src.page} من اللائحة" loading="eager"></a>
      <div class="cap">${icon('book', 11)} ${art ? 'النص كما هو مطبوع' : 'صفحة ' + AR(src.page)}
        <span class="lat">p.${src.page}</span></div></div>
  </div>`;

  return head + text + scan + hits + note;
}

function renderDock() {
  const a = state.dock && state.answers.get(state.dock.id);
  const k = state.dock ? state.dock.k : 0;
  const head = (a) ? `
      ${icon('file', 14)}<span class="t">الدليل من اللائحة</span>
      ${a.sources[k] ? `<span class="chip mint">ص ${ar(parseSource(a.sources[k]).page)}</span>` : ''}
      <span class="chip plain">${ar(k + 1)} من ${ar(a.sources.length || 1)}</span>
      <div class="nav">
        <button data-nav="-1" title="المصدر السابق">${icon('chevR', 12)}</button>
        <button data-nav="1" title="المصدر التالي">${icon('chevL', 12)}</button>
        <button class="close" data-close title="اقفل الدليل">${icon('x', 14)}</button>
      </div>` : `${icon('file', 14)}<span class="t">الدليل من اللائحة</span>`;
  const body = a ? dockBodyHtml(a, k) : `<div class="dock-empty">اضغط على أي مصدر تحت أي إجابة، وهنا يفتح النص
      اللي القرار اتبنى عليه: المادة، البند، وصفحتها في ملف اللائحة.</div>`;
  ['dock', 'sheet'].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.querySelector('.dock-h').innerHTML = head;
    el.querySelector('.dock-b').innerHTML = body;
    el.querySelectorAll('[data-nav]').forEach((b) => b.onclick = () => {
      const n = a.sources.length;
      state.dock.k = (state.dock.k + Number(b.dataset.nav) + n) % n;
      renderDock();
    });
    el.querySelectorAll('[data-close]').forEach((b) => b.onclick = () => openSheet(false));
  });
  /* the dock only takes room once there is something to show */
  const dockEl = document.getElementById('dock');
  if (dockEl) dockEl.hidden = !a;
  document.querySelectorAll('.cite').forEach((c) => {
    c.classList.toggle('on', !!a && state.turns[+c.dataset.i] && state.turns[+c.dataset.i].ans.id === a.id && +c.dataset.k === k);
  });
}

function openDock(ans, k) {
  state.dock = { id: ans.id, k };
  renderDock();
  if (window.innerWidth <= 1100) openSheet(true);
}

function openSheet(on) {
  const sheet = document.getElementById('sheet'), scrim = document.getElementById('scrim');
  if (!sheet) return;
  sheet.classList.toggle('open', on);
  scrim.classList.toggle('open', on);
}

/* ---------- chat view ---------- */
function chatView() {
  const view = document.getElementById('view');
  view.innerHTML = `
    <aside class="hist" id="hist" aria-label="المحادثات المحفوظة">
      <div class="hist-h"><b>محادثاتي</b>
        <button class="hist-new" id="hist-new" title="محادثة جديدة">${icon('plus', 12)} جديدة</button></div>
      <div class="hist-list" id="hist-list"></div>
      <div class="hist-foot">محفوظة في المتصفح ده بس · مفيش حساب ومفيش رفع للسيرفر</div>
    </aside>
    <main class="convo">
      <div class="rec">${recStrip()}
        <button class="hist-toggle" id="hist-toggle" title="المحادثات">${icon('clock', 13)}<span class="ht-label">محادثاتي</span></button></div>
      <div class="thread" id="thread"></div>
      <div class="composer"><div class="inner">
        <div class="greet" id="greet" role="status" aria-live="polite">
          <div class="greet-inner">
            <span class="mascot" aria-hidden="true">${mascotSvg()}</span>
            <span class="greet-bubble"></span>
            <span class="greet-shadow" aria-hidden="true"></span>
          </div>
        </div>
        <div class="input">
          <span class="mascot sm" aria-hidden="true">${mascotSvg()}</span>
          <textarea id="q" rows="1" placeholder="اسأل عن اللائحة، أو اكتب كود مقرر…"></textarea>
          <button class="mode" id="mode" title="الوضع: اللائحة أو إجابة عامة">وضع اللائحة</button>
          <span class="hint"><span class="kbd">⏎</span> إرسال <span class="kbd">⇧⏎</span> سطر جديد</span>
          <button class="send" id="send" title="إرسال">${icon('send', 14)}</button>
        </div>
      </div></div>
    </main>
    <aside class="dock" id="dock">
      <div class="dock-h"></div><div class="dock-b"></div>
    </aside>
    <div class="scrim" id="scrim"></div>
    <div class="sheet" id="sheet"><div class="grab"></div><div class="dock-h"></div><div class="dock-b"></div></div>`;

  const ta = document.getElementById('q');
  const send = document.getElementById('send');
  const grow = () => { ta.style.height = 'auto'; ta.style.height = Math.min(120, ta.scrollHeight) + 'px'; };
  ta.addEventListener('input', grow);
  ta.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); doSend(); }
  });
  send.onclick = doSend;

  document.getElementById('scrim').onclick = () => openSheet(false);
  document.getElementById('sheet').querySelector('.grab').onclick = () => openSheet(false);

  function doSend() {
    const q = ta.value;
    ta.value = ''; grow();
    ask(q);
  }
  renderThread(false);
  renderDock();
  histRender();
  const modeBtn = document.getElementById('mode');
  if (modeBtn) modeBtn.onclick = () => {
    state.mode = state.mode === 'general' ? 'advisor' : 'general';
    modeBtn.textContent = state.mode === 'general' ? 'وضع عام' : 'وضع اللائحة';
    modeBtn.classList.toggle('on', state.mode === 'general');
  };
  document.getElementById('hist-new').onclick = histNew;
  document.getElementById('hist-toggle').onclick = () => histToggle();
  document.querySelectorAll('[data-hist]').forEach((b) => b.onclick = () => histOpen(b.dataset.hist));
  if (window.greet) greet.greetSoon(900);
}
