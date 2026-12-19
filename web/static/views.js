async function exportAnswerPdf(a) {
  if (!a) return;
  try {
    const res = await fetch('/api/export', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ answer_id: a.id, payload: a }),
    });
    if (!res.ok) throw new Error((await res.text()).slice(0, 200) || res.statusText);
    const url = URL.createObjectURL(await res.blob());
    const link = document.createElement('a');
    link.href = url; link.download = `csc4103-${a.id || 'answer'}.pdf`;
    document.body.appendChild(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  } catch (e) { alert('مش قدرت أعمل الـPDF: ' + e.message); }
}
/* why trace, course map, course detail, regulation browser, router */

function setTabs(tab) {
  document.querySelectorAll('[data-tab]').forEach((a) => a.classList.toggle('on', a.dataset.tab === tab));
}

/* ---------- WHY ---------- */
async function whyView(id) {
  const view = document.getElementById('view');
  let a = state.answers.get(id);
  if (!a) {
    try { a = await api('/api/answer/' + id); state.answers.set(id, a); }
    catch (e) {
      view.innerHTML = `<div class="page"><div class="wrap"><div class="crumb"><a href="#/chat">المحادثة</a></div>
        <div class="card"><div class="card-b">التتبّع ده مش محفوظ بعد إعادة التحميل. اسأل السؤال تاني من المحادثة
        وهتلاقي زر «ليه؟» تحت الإجابة.</div></div></div></div>`;
      return;
    }
  }
  const v = VERDICT[a.verdict] || VERDICT.unknown;
  const rel = a.rules.filter((r) => r.relevant);
  const blocker = rel.find((r) => r.blocks);
  const art = a.sources.map(parseSource).find((s) => s.kind === 'article');

  const decision = `<div class="card">
    <div class="card-h">${icon('scale', 14)}<span class="t">القرار</span>
      <span class="lbl">${ar(a.ms)} م.ث · ${ar(a.rules.length)} قاعدة في المحرك</span></div>
    <div class="sec"><h4>الإجابة</h4><div class="a-body" style="max-width:none">${txt(a.answer, { lead: true })}</div></div>
    <div class="sec"><h4>معنى ده ليك</h4><p style="color:var(--tx-2)">${esc(a.meaning)}</p></div>
    <div class="sec"><h4>تعمل إيه بعد كده</h4><p>${esc(a.next.replace(/^-\s*/, ''))}</p></div>
    ${(a.fact_lines && a.fact_lines.length) ? `<div class="sec"><h4>القيم اللي اتستخدمت</h4>
      ${a.fact_lines.map((l, k) => `<div class="prem"><span class="b${(a.facts_used[k] || {}).source === 'question' ? ' q' : ''}"></span>
        <div class="t">${esc(l.replace(/^-\s*/, ''))}</div></div>`).join('')}
      <p class="lbl" style="margin-top:8px">«من سؤالك» يعني القيمة دي جاية من السؤال نفسه مش من السجل التجريبي، واتستخدمت في الإجابة دي بس.</p></div>` : ''}
  </div>`;

  const blockerCard = blocker ? `<div class="card" style="border-color:var(--bad-line)">
    <div class="card-h">
      <span class="id" style="font-family:var(--num);font-size:11px;border:1px solid var(--line);border-radius:4px;padding:0 6px;color:var(--tx-2)">${blocker.id}</span>
      <span class="t">${esc(blocker.title_ar || blocker.title)}</span>
      <span class="st bad">${(STATUS[blocker.status] || {}).ar || blocker.status}</span>
      <span class="chip red">قاعدة مانعة</span>
      <span class="lbl">مادة ${AR(blocker.article)} · ص ${AR(blocker.page)}</span>
    </div>
    <div class="sec">${(blocker.premises_ar.length ? blocker.premises_ar : blocker.premises).map((p) => `
      <div class="prem"><span class="b"></span><div class="t">${esc(p.text)}<span class="s">${esc(p.source)}</span></div></div>`).join('')}</div>
    <div class="sec"><div class="concl"><span class="cap">إذن</span>${esc(blocker.message_ar || blocker.message)}</div></div>
  </div>` : '';

  const checked = `<div class="card">
    <div class="card-h">${icon('layers', 14)}<span class="t">القواعد اللي اتفحصت</span>
      <span class="lbl">${ar(rel.length)} مؤثرة · ${ar(a.rules.length - rel.length)} اتراجعت ومش محتاجة</span></div>
    <div class="rtable">
      <div class="rhead"><span>القاعدة</span><span>العنوان</span><span>النتيجة</span><span class="pgs-h">الموضع</span></div>
      ${a.rules.map((r) => {
        const st = STATUS[r.status] || { ar: r.status, cls: 'neutral' };
        const cls = st.cls === 'ok' ? 'ok' : st.cls === 'bad' ? 'bad' : st.cls === 'warn' ? 'warn' : '';
        return `<div class="rline ${r.relevant ? '' : 'dim'}">
          <span class="id">${r.id}</span>
          <span class="t">${esc(r.title_ar || r.title)}</span>
          <span class="st ${cls}">${st.ar}</span>
          <span class="pgs">م ${AR(r.article)} · ص ${AR(r.page)}</span>
        </div>`;
      }).join('')}
    </div>
  </div>`;

  const trace = `<details class="card"><summary class="card-h">
      ${icon('route', 14)}<span class="t">تتبّع المحرك الخام</span>
      <span class="lbl">زي ما بيتطبع في الـCLI</span>
      <span class="chev">${icon('chevDown', 14)}</span></summary>
      <div style="padding:0 12px 12px"><pre class="trace">${esc(a.trace.join('\n'))}</pre></div></details>`;

  const side = `
    <div class="card"><div class="card-h">${icon('book', 14)}<span class="t">المصادر</span>
      <span class="lbl">${ar(a.sources.length)}</span></div>
      <div style="padding:10px">${a.sources.map((s, k) => { const src = parseSource(s);
        return `<button class="srcrow" data-k="${k}"><span class="pg">ص ${ar(src.page)}</span>
          <span class="body"><span class="t">${esc(sourceLabel(src))}</span>
          <span class="s">${esc(s)}</span></span></button>`; }).join('')}</div></div>
    <div class="card"><div class="card-h">${icon('search', 14)}<span class="t">المقتطفات المسترجعة</span>
      <span class="lbl">BM25</span></div>
      <div style="padding:6px 14px">${a.hits.map((h) => `<div class="hit">
        <span>ص ${ar(h.page)} · ${esc(h.title || h.kind)}</span>
        <span class="num" style="font-size:10px;color:var(--tx-3)">${ar(h.score, 1)}</span>
        <span class="bar"><i style="width:${Math.round((h.score / (a.hits[0].score || 1)) * 100)}%"></i></span></div>`).join('')}</div></div>
    <div class="card"><div class="card-h">${icon('route', 14)}<span class="t">مسار الشرح</span></div>
      <div style="padding:6px 14px 12px"><div class="kv">
        <div class="k">كاتب النص</div><div class="v">${a.generated_by === 'model' ? 'موديل لغوي' : 'قوالب المحرك'}</div>
        <div class="k">السبب</div><div class="v lat" style="font-size:10.5px;color:var(--tx-2);unicode-bidi:plaintext;direction:ltr;text-align:start">${esc(a.generated_note)}</div>
        <div class="k">قصد السؤال</div><div class="v">${INTENT[a.intent] || a.intent}</div>
        <div class="k">الفهرس</div><div class="v num">${ar(state.boot.stats.chunks)} مقتطف · ${ar(state.boot.stats.articles)} مادة</div>
      </div></div></div>
    ${art ? `<div class="doc"><a href="/regulation.pdf#page=${art.page}" target="_blank" rel="noopener">
      <img src="/img/article/${encodeURIComponent(art.article)}.png" alt="مادة ${art.article}"></a>
      <div class="cap">${icon('book', 11)} مادة ${AR(art.article)} في ملف اللائحة<span class="lat">p.${art.page}</span></div></div>` : ''}`;

  view.innerHTML = `<div class="page"><div class="wrap">
    <div class="crumb"><a href="#/chat">المحادثة</a><span class="sepc">/</span><b>تتبّع القرار</b></div>
    <div class="head">
      <div class="pg-badge">${icon('route', 24)}</div>
      <div class="tt"><h1 class="h1">ليه القرار ده؟</h1>
        <div class="h1s">تتبّع كامل من السؤال للمصدر: القاعدة اللي حكمت، مقدماتها، وكل قاعدة اتراجعت.</div></div>
      <div class="acts">
        ${art ? `<a class="btn" href="/regulation.pdf#page=${art.page}" target="_blank" rel="noopener">${icon('file', 13)} مادة ${AR(art.article)} · ص ${AR(art.page)}</a>` : ''}
        <a class="btn" href="#/chat">${icon('chat', 13)} ارجع للمحادثة</a>
        <button class="btn mint" id="export">${icon('external', 13)} تصدير JSON</button>
      </div>
    </div>
    <div class="qblock">
      <span class="qmark">${icon('quote', 18)}</span>
      <div style="min-width:0;flex:1">
        <div class="qt">«${esc(a.question)}»</div>
        <div class="qm">
          <span class="vtag ${v.cls}">${v.ar}</span>
          <span class="tag">${INTENT[a.intent] || a.intent}</span>
          <span class="tag lat">${a.intent}</span>
          <span class="chip plain">CGPA ${ar(state.boot.record.cgpa, 2)}</span>
          <span class="chip plain">${ar(state.boot.record.credits_passed)} ساعة مجتازة</span>
          <span class="chip plain">${ar(state.boot.record.registered_hours)} مسجلة</span>
        </div>
      </div>
    </div>
    <div class="grid" style="margin-top:16px"><div class="stack">${decision}${blockerCard}${checked}${trace}</div>
      <div class="stack">${side}</div></div>
  </div></div>`;
  hydrateIcons(view);
  const ex = document.getElementById('export');
  if (ex) ex.onclick = () => {
    const blob = new Blob([JSON.stringify(a, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url; link.download = 'why-' + a.id + '.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  };
  view.querySelectorAll('.srcrow').forEach((b) => b.onclick = () => {
    state.dock = { id: a.id, k: +b.dataset.k };
    location.hash = '#/chat';
    setTimeout(() => { renderDock(); if (window.innerWidth <= 1100) openSheet(true); }, 60);
  });
}

/* ---------- COURSE MAP ---------- */
const LEVEL_CLASS = (i) => 'lvl-' + Math.min(i + 1, 4);

function graphIndex(g) {
  const levels = [...new Set(g.nodes.map((n) => n.level || 1))].sort((x, y) => x - y);
  const byLevel = new Map(levels.map((l) => [l, []]));
  g.nodes.forEach((n) => byLevel.get(n.level || 1).push(n));
  byLevel.forEach((list) => list.sort((a, b) => (a.semester || 0) - (b.semester || 0) || a.id.localeCompare(b.id)));
  return { levels, byLevel };
}

function courseOf(g, code) { return g.nodes.find((x) => x.id === code); }
function prereqsOf(g, code) { return g.edges.filter((e) => e.target === code).map((e) => e.source); }
function unlocksOf(g, code) { return g.edges.filter((e) => e.source === code).map((e) => e.target); }

function detailHtml(g, code) {
  if (!code) return `<div class="dempty">${icon('pin', 22)}
    <div>اختر مقرر من الخريطة،<br>وهنا تظهر تفاصيله ومتطلباته السابقة.</div></div>`;
  const n = courseOf(g, code);
  if (!n) return '';
  const pre = prereqsOf(g, code);
  const dangling = (g.dangling || []).includes(code);
  return `<div class="dcard">
    <div class="dcode"><span>${n.id}${icon('cap', 13)}</span></div>
    <div class="dc-h"><h3>${esc(n.title_ar || n.title_en)}</h3></div>
    <div class="drow"><span class="ic">${icon('doc', 15)}</span><span class="v en">${esc(n.title_en)}</span></div>
    <div class="drow"><span class="ic">${icon('chart', 15)}</span><span class="k">المستوى</span><span class="v">${AR(n.level || '')}</span></div>
    <div class="drow"><span class="ic">${icon('clock', 15)}</span><span class="k">الساعة</span><span class="v num">${AR(n.credit_h || 0)}</span></div>
    <div class="drow"><span class="ic">${icon('check', 15)}</span><span class="k">المتطلبات السابقة</span><span class="v num">${AR(pre.length)}</span></div>
    ${pre.length ? `<div class="dchips">${pre.map((c) => `<button class="dchip" data-code="${c}">${c}</button>`).join('')}</div>` : ''}
    ${dangling ? '<div class="chip red" style="margin-top:8px">متطلب مطبوع في اللائحة بس مش مقرر في الكتالوج</div>' : ''}
    <div class="dfoot">
      <a class="dbtn" href="#/course/${encodeURIComponent(code)}">عرض تفاصيل المادة ${icon('chevL', 15)}</a>
      <button class="dbtn ghost" id="explore">${icon('compass', 14)} استكشاف المقررات</button>
    </div>
  </div>`;
}

async function graphView() {
  const view = document.getElementById('view');
  view.innerHTML = `<div class="page fit"><div class="wrap">
    <div class="head">
      <div class="pg-badge">${icon('pin', 24)}</div>
      <div class="tt"><h1 class="h1">خريطة المقررات</h1>
        <div class="h1s">اختر المقرر أو المستوى لعرض تفاصيل التفاعل</div></div>
    </div>
    <div class="cmap-tools">
      <label class="gsearch">${icon('search', 14)}<input id="gq" placeholder="دوّر بكود أو اسم مقرر…"></label>
      <span class="chip plain">${ar(state.boot.stats.courses)} مقرر</span>
      <span class="chip plain">${ar(state.boot.stats.edges)} علاقة متطلبات</span>
      <span class="chip ok">${ar(state.boot.record.passed.length)} مقرر ناجح في سجلك</span>
    </div>
    <div class="cmap">
      <section class="board" id="board"></section>
      <aside class="detail" id="detail"></aside>
    </div>
  </div></div>`;

  const g = state.graph || (state.graph = await api('/api/graph'));
  const { levels, byLevel } = graphIndex(g);
  const passed = new Set(state.boot.record.passed);
  const myLevel = state.boot.record.level;
  const board = document.getElementById('board');
  const detail = document.getElementById('detail');

  board.innerHTML = levels.map((l) => `
    <div class="lvl">
      <div class="lvl-h${l === myLevel ? ' mine' : ''}"><span>المستوى ${AR(l)}</span><i class="dot"></i>
        <span class="n">${ar((byLevel.get(l) || []).length)}</span></div>
      <div class="lvl-rows" data-level="${l}">
        ${byLevel.get(l).map((n, i) => `<button class="crow ${passed.has(n.id) ? 'passed' : ''}" data-code="${n.id}">
          <span class="crow-i">${AR(i + 1)}</span>
          <span class="crow-c">${n.id}</span>
          <span class="chev">${icon('chevR', 12)}</span>
        </button>`).join('')}
      </div>
    </div>`).join('');

  const firstOfLevel = (byLevel.get(myLevel) || byLevel.get(levels[0]) || [])[0];
  let sel = firstOfLevel ? firstOfLevel.id : null;
  const paint = () => {
    board.querySelectorAll('.crow').forEach((b) => b.classList.toggle('sel', b.dataset.code === sel));
    detail.innerHTML = detailHtml(g, sel);
    detail.querySelectorAll('[data-code]').forEach((b) => b.onclick = () => { sel = b.dataset.code; paint(); });
    const ex = detail.querySelector('#explore');
    if (ex) ex.onclick = () => {
      sel = null; paint();
      const q = document.getElementById('gq');
      if (q) { q.value = ''; q.focus(); board.querySelectorAll('.crow').forEach((b) => b.classList.remove('dimmed')); }
    };
  };
  board.querySelectorAll('.crow').forEach((b) => b.onclick = () => { sel = b.dataset.code; paint(); });
  paint();
  if (sel) {
    const on = board.querySelector('.crow.sel');
    if (on) on.scrollIntoView({ block: 'nearest' });
  }

  const q = document.getElementById('gq');
  q.oninput = () => {
    const v = q.value.trim().toLowerCase();
    board.querySelectorAll('.crow').forEach((b) => {
      const t = (state.boot.titles[b.dataset.code] || {}).ar || '';
      b.classList.toggle('dimmed', !!v && !(b.dataset.code.toLowerCase().includes(v) || t.includes(q.value.trim())));
    });
  };
  hydrateIcons(view);


  const want = new URLSearchParams(location.search).get('sel');
  if (want && courseOf(g, want)) { sel = want; paint(); }
}

/* ---------- COURSE DETAIL ---------- */
function carPages(n) {
  const total = state.boot.stats.pages || 1;
  const start = Math.max(1, Math.min(n.page || 1, total));
  const out = [];
  for (let i = 0; i < 3 && start + i <= total; i++) out.push(start + i);
  return out;
}

function prereqListHtml(g, code) {
  const pre = prereqsOf(g, code);
  if (!pre.length) return `<li><span class="b"></span><span>مفيش متطلبات سابقة مسجلة للمقرر ده، ينفع يتسجل لوحده.</span></li>`;
  const passed = new Set(state.boot.record.passed);
  return pre.map((c) => {
    const n = courseOf(g, c) || {};
    const ok = passed.has(c);
    return `<li><span class="b"></span><span>${c}${n.title_ar ? ' · ' + esc(n.title_ar) : ''}
      <span class="ref">(${ok ? 'ناجح' : 'لسه'}، ص.${n.page || '—'})</span></span></li>`;
  }).join('');
}

async function courseView(code) {
  const view = document.getElementById('view');
  const g = state.graph || (state.graph = await api('/api/graph'));
  const n = courseOf(g, code);
  if (!n) {
    view.innerHTML = `<div class="page"><div class="wrap"><div class="crumb"><a href="#/graph">خريطة المقررات</a></div>
      <div class="card"><div class="card-b">المقرر ${esc(code)} مش موجود في الكتالوج.</div></div></div></div>`;
    return;
  }
  const pages = carPages(n);
  const up = unlocksOf(g, code);
  view.innerHTML = `<div class="page"><div class="wrap">
    <div class="crumb"><a href="#/graph">خريطة المقررات</a><span class="sepc">/</span><b>${n.id}</b></div>
    <div class="cgrid">
      <div class="cmain">
        <div class="head">
          <div class="pg-badge">${icon('cap', 24)}</div>
          <div class="tt"><h1 class="h1">${esc(n.title_ar || n.title_en)}</h1>
            <div class="h1s">متطلبات التتابع والمصادر من اللائحة · <span class="lat">${n.id}</span> · ${esc(n.title_en)}</div></div>
        </div>
        <div class="qask"><span class="av">أ</span> إيه متطلبات ${n.id}؟</div>
        <div class="qcard">
          <div class="qc-h"><h3>متطلبات المقرر</h3>
            <span class="qc-ic">${icon('layers', 20)}</span></div>
          <ul class="qlist">${prereqListHtml(g, code)}</ul>
          ${up.length ? `<div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--line)">
            <div class="lbl" style="margin-bottom:7px">المقررات اللي بتفتح بعد كده (${ar(up.length)})</div>
            <div class="dchips">${up.slice(0, 10).map((c) => `<a class="dchip" href="#/course/${encodeURIComponent(c)}">${c}</a>`).join('')}</div></div>` : ''}
        </div>
        <div class="qcard">
          <div class="qc-h"><h3>ملاحظات وشرح</h3>
            <span class="qc-ic"><span class="mascot" aria-hidden="true">${mascotSvg()}</span></span></div>
          <div id="notes"><div class="skel" style="width:70%"></div><div class="skel" style="width:52%"></div></div>
        </div>
        <div class="qbar">
          <span class="mascot sm" aria-hidden="true">${mascotSvg()}</span>
          <input id="cq" placeholder="اكتب سؤالك هنا…">
          <button class="send" id="csend" title="إرسال">${icon('send', 15)}</button>
        </div>
      </div>

      <aside class="cside">
        <div class="stud"><span class="lg">${icon('bookOpen', 18)}</span>
          <div class="nm"><b>BUA</b><span class="s">Badr University</span></div>
          <span class="chip plain">الفصل الحالي</span></div>

        <div class="car" id="car">
          <button class="car-nav" id="cprev" title="السابق">${icon('chevR', 14)}</button>
          <div class="car-view"><img id="cimg" src="/img/page/${pages[0]}.png" alt="صفحة من اللائحة"></div>
          <button class="car-nav" id="cnext" title="التالي">${icon('chevL', 14)}</button>
          <span class="car-count" id="ccount">١ / ${AR(pages.length)}</span>
          <span class="car-zoom"><button id="czin" title="تكبير">${icon('plus', 12)}</button>
            <button id="czout" title="تصغير">${icon('minus', 12)}</button></span>
        </div>

        <a class="ctitle" href="/regulation.pdf#page=${n.page || 1}" target="_blank" rel="noopener">
          <span class="ic">${icon('book', 15)}</span><b>${esc(n.title_ar || n.title_en)}</b>
          <span class="ch">${icon('chevL', 14)}</span></a>

        <div class="tiles">
          <div class="tile"><span class="th">${icon('chart', 11)} المستوى</span><b>${AR(n.level || '')}</b></div>
          <div class="tile"><span class="th">${icon('clock', 11)} الساعة</span><b class="num">${AR(n.credit_h || 0)}</b></div>
          <div class="tile"><span class="th">${icon('check', 11)} المتطلبات</span><b class="num">${AR(prereqsOf(g, code).length)}</b></div>
        </div>

        <button class="dbtn" id="ask-course">${icon('chat', 15)} اسأل المستشار عن المادة</button>
      </aside>
    </div>
  </div></div>`;
  hydrateIcons(view);

  /* carousel */
  let idx = 0, scale = 1;
  const img = document.getElementById('cimg');
  const count = document.getElementById('ccount');
  const paintCar = () => {
    img.src = `/img/page/${pages[idx]}.png`;
    img.style.transform = `scale(${scale})`;
    count.textContent = `${AR(idx + 1)} / ${AR(pages.length)}`;
  };
  document.getElementById('cprev').onclick = () => { idx = (idx - 1 + pages.length) % pages.length; paintCar(); };
  document.getElementById('cnext').onclick = () => { idx = (idx + 1) % pages.length; paintCar(); };
  document.getElementById('czin').onclick = () => { scale = Math.min(2, scale + 0.2); paintCar(); };
  document.getElementById('czout').onclick = () => { scale = Math.max(1, scale - 0.2); paintCar(); };

  /* the follow-up bar */
  const cq = document.getElementById('cq');
  const go = () => {
    const q = cq.value.trim() || `إيه متطلبات ${n.id}؟`;
    location.hash = '#/chat';
    setTimeout(() => ask(q), 90);
  };
  document.getElementById('csend').onclick = go;
  cq.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); go(); } });
  document.getElementById('ask-course').onclick = () => {
    location.hash = '#/chat';
    setTimeout(() => ask(`ينفع أسجل ${n.id}؟`), 90);
  };

  /* the explanation card, straight from the engine */
  try {
    const a = await api('/api/ask', { question: `إيه متطلبات ${n.id}؟`, record: state.boot.record });
    state.answers.set(a.id, a);
    const v = VERDICT[a.verdict] || VERDICT.unknown;
    const notes = document.getElementById('notes');
    if (!notes) return;
    notes.innerHTML = `
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
        <span class="vtag ${v.cls}">${v.ar}</span>
        <span class="tag">${INTENT[a.intent] || a.intent}</span>
        <span class="lbl" style="margin-inline-start:auto">${ar(a.ms)} م.ث</span></div>
      <p class="qnote">${esc(a.meaning)}</p>
      ${a.next ? `<p class="qnote" style="margin-top:8px"><b>الخطوة التالية:</b> ${esc(a.next.replace(/^-\s*/, ''))}</p>` : ''}
      <div class="cites" style="margin-top:12px">${a.sources.slice(0, 4).map((s, k) => {
        const src = parseSource(s);
        return `<div class="cite" style="cursor:default"><span class="n">${ar(k + 1)}</span>
          <span class="t">${esc(sourceLabel(src))}</span><span class="pg">ص ${ar(src.page)}</span></div>`;
      }).join('')}</div>
      <div class="a-foot"><div class="meta"><span>${ar(a.hits.length)} مقتطف مسترجع · BM25</span></div>
        <div class="acts"><a class="why" href="#/why/${a.id}">${icon('route', 13)} ليه؟</a>
        <button class="pdf" data-pdf="${a.id}" title="نزّل الإجابة PDF">${icon('doc', 13)} PDF</button></div></div>`;
    const pdfBtn = notes.querySelector('[data-pdf]');
    if (pdfBtn) pdfBtn.onclick = () => exportAnswerPdf(a);
  } catch (e) {
    const notes = document.getElementById('notes');
    if (notes) notes.innerHTML = `<p class="qnote">تعذّر الوصول للمحرك: ${esc(e.message || '')}</p>`;
  }
}

/* ---------- REGULATION ---------- */
function regulationView() {
  const view = document.getElementById('view');
  const arts = state.boot.articles;
  let sel = arts.find((a) => String(a.article) === '9') || arts[0];
  view.innerHTML = `<div class="page"><div class="wrap">
    <div class="head">
      <div class="pg-badge">${icon('bookOpen', 26)}</div>
      <div class="tt"><h1 class="h1">اللائحة</h1>
        <div class="h1s">${ar(arts.length)} مادة مستخرجة من ملف اللائحة، وكل مادة مربوطة بصفحتها.
          القواعد في المحرك بتشاور على المادة دي بالظبط.</div></div>
      <div class="acts"><a class="btn" href="/regulation.pdf" target="_blank" rel="noopener">${icon('external', 12)} الملف الأصلي</a></div>
    </div>
    <div class="rwrap">
      <div class="rlist" id="rlist">${arts.map((a) => `<button class="ritem" data-art="${esc(a.article)}">
        <span class="n">${AR(a.article)}</span><span class="t">${esc(a.title_en)}</span></button>`).join('')}</div>
      <div id="rdoc"></div>
    </div></div></div>`;
  const doc = document.getElementById('rdoc');
  const show = () => {
    doc.innerHTML = `<div class="card"><div class="card-h">
        <span class="chip mint">مادة ${AR(sel.article)}</span><span class="chip plain">ص ${ar(sel.page)}</span>
        <span class="lbl" style="margin-inline-start:auto">${esc(sel.title_en)}</span></div>
      <div style="padding:12px">${articleClauses(sel.text_ar, null).map((c) => `<p class="clause">
        ${c.num ? `<span class="cn">${AR(c.num)}</span>` : '<span class="cn"></span>'}<span>${esc(c.text)}</span></p>`).join('')}</div>
      <div class="doc" style="border:0;border-top:1px solid var(--line);border-radius:0"><a href="/regulation.pdf#page=${sel.page}" target="_blank" rel="noopener"><img src="/img/article/${encodeURIComponent(sel.article)}.png" alt="مادة ${sel.article}"></a>
        <div class="cap">${icon('book', 11)} النص كما هو مطبوع<span class="lat">p.${sel.page}</span></div></div></div>`;
    document.querySelectorAll('.ritem').forEach((b) => b.classList.toggle('on', b.dataset.art === String(sel.article)));
  };
  document.querySelectorAll('.ritem').forEach((b) => b.onclick = () => {
    sel = arts.find((a) => String(a.article) === b.dataset.art); show();
  });
  show();
  hydrateIcons(view);
}

/* ---------- router ---------- */
async function route() {
  const h = location.hash || '#/chat';
  if (h.startsWith('#/why/')) {
    setTabs('chat');
    await whyView(h.slice(6));
  } else if (h.startsWith('#/course/')) {
    setTabs('graph');
    await courseView(decodeURIComponent(h.slice(9)));
  } else if (h.startsWith('#/graph')) {
    setTabs('graph');
    await graphView();
  } else if (h.startsWith('#/regulation')) {
    setTabs('regulation');
    regulationView();
  } else {
    setTabs('chat');
    chatView();
  }
  document.body.dataset.ready = '1';
}

document.addEventListener('keydown', (e) => {
  const typing = ['TEXTAREA', 'INPUT'].includes(document.activeElement.tagName);
  if (e.key === 'Escape') {
    if (document.getElementById('sheet') && document.getElementById('sheet').classList.contains('open')) { openSheet(false); return; }
    if (location.hash && location.hash !== '#/chat') location.hash = '#/chat';
    return;
  }
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if (location.hash && location.hash !== '#/chat') { location.hash = '#/chat'; setTimeout(() => { const q = document.getElementById('q'); if (q) q.focus(); }, 80); }
    else { const q = document.getElementById('q'); if (q) q.focus(); }
    return;
  }
  if (typing) return;
  const a = state.dock && state.answers.get(state.dock.id);
  if (a && /^[1-9]$/.test(e.key)) {
    const k = Number(e.key) - 1;
    if (k < a.sources.length) { state.dock.k = k; renderDock(); if (window.innerWidth <= 1100) openSheet(true); }
  }
});

window.addEventListener('hashchange', route);

(async function boot() {
  state.boot = await api('/api/bootstrap');
  document.getElementById('stat-chunks').textContent = ar(state.boot.stats.chunks);
  const bell = document.getElementById('bell-btn');
  if (bell) bell.onclick = () => {
    if (state.lastAnswer) location.hash = '#/why/' + state.lastAnswer;
    else { location.hash = '#/chat'; }
  };
  const fb = document.getElementById('focus-btn');
  if (fb) fb.onclick = () => {
    if (location.hash && location.hash !== '#/chat') location.hash = '#/chat';
    setTimeout(() => { const q = document.getElementById('q'); if (q) q.focus(); }, 80);
  };
  const params = new URLSearchParams(location.search);
  await route();
  if (params.has('demo')) {
    location.hash = '#/chat';
    await route();
    if (params.has('typing')) {
      const ans = await api('/api/ask', { question: 'عديت CSB2104 وAIN3102، ينفع أسجل AIN4102؟',
                                          record: state.boot.record });
      const partial = ans.answer.split('\n').slice(0, 7).join('\n');
      state.turns = [{ q: ans.question, ans: null, step: 2, streaming: true, partial }];
      renderThread(false);
      document.body.dataset.ready = '1';
      hydrateIcons(document);
      return;
    }
    if (params.get('demo') === 'stream') {
      await ask('عديت CSB2104 وAIN3102، ينفع أسجل AIN4102؟');
    } else {
      await ask('كم الحد الأقصى للساعات في الفصل ده؟');
      await ask('ينفع أسجل AIN4102؟');
    }
    if (params.has('seed') && window.histSave) {
      const now = Date.now();
      const seed = [
        ['كم الحد الأقصى للساعات في الفصل ده؟', 1],
        ['ينفع أسجل AIN4102؟', 2],
        ['معدلي 3.5، إيه تقديري؟', 3],
      ];
      const list = seed.map(([q, n], k) => ({ id: 'seed' + k, ts: now - (k + 1) * 3600e3,
        turns: [{ q, ans: state.answers.get(state.lastAnswer) || null }] }));
      histSave(list);
      histRender();
    }
    if (params.has('hist')) { if (window.histToggle) histToggle(true); }
    if (params.get('demo') === 'why') {
      location.hash = '#/why/' + state.lastAnswer;
      await route();
    }
    document.body.dataset.ready = '1';
  }
  hydrateIcons(document);
})();
