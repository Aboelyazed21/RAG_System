/* The robot's greeting: it rises from behind the input bar, says hello, and slides back down.

   Rules it keeps:
     - the movement is a CSS transform on an absolutely positioned, clipped layer, so nothing in
       the page moves: no reflow, no gap, no shift of the thread or the composer;
     - the layer is pointer-events:none, so every click still lands on the textarea;
     - it never interrupts: not while the student is typing (or has a draft), not while an answer
       is being fetched, and not for a few seconds after an answer lands, when it is being read;
     - prefers-reduced-motion turns the slide off and leaves a plain fade in and out.

   Two URL flags exist for demos and screenshots, nothing else uses them:
     ?greet=hold   pin the greeting up (no timers)
     ?greet=off    never greet
*/
(function () {
  const HOLD_MS = 2200;          // how long the bubble stays up
  const RISE_MS = 620;           // the CSS transition, plus a little
  const COOLDOWN_MS = 45000;     // at most one greeting in this window
  const READ_MS = 12000;         // an answer landing counts as "being read" for this long
  const params = new URLSearchParams(location.search);
  const mode = params.get('greet') || 'auto';

  let last = 0;
  let busy = false;
  let hideTimer = 0;

  function greetingText() {
    const lang = String(document.documentElement.lang || 'ar').toLowerCase();
    return lang.startsWith('ar') ? 'مرحبا' : 'Hello';
  }

  function box() {
    return document.getElementById('greet');
  }

  /* May the robot come up right now? Everything here is a reason NOT to interrupt. */
  function allowed() {
    if (mode === 'off') return false;
    if (busy) return false;
    if (document.hidden) return false;
    if (Date.now() - last < COOLDOWN_MS) return false;
    const ta = document.getElementById('q');
    if (!ta) return false;                            // not on the chat view
    if (document.activeElement === ta) return false;   // the student is typing
    if (String(ta.value || '').trim()) return false;   // there is a draft in the box
    const turns = (window.state && state.turns) || [];
    if (turns.some((t) => !t.ans && !t.err)) return false;   // an answer is on its way
    const lastAnswerAt = (window.state && state.lastAnswerAt) || 0;
    if (Date.now() - lastAnswerAt < READ_MS) return false;    // an answer is being read
    return true;
  }

  function show() {
    const el = box();
    if (!el) return;
    const bubble = el.querySelector('.greet-bubble');
    if (bubble) bubble.textContent = greetingText();
    busy = true;
    last = Date.now();
    el.classList.add('on');
    if (mode === 'hold') el.classList.add('hold');
    if (mode === 'hold') return;                       // pinned for a screenshot
    clearTimeout(hideTimer);
    hideTimer = setTimeout(hide, HOLD_MS + RISE_MS);
  }

  function hide() {
    const el = box();
    if (!el) { busy = false; return; }
    el.classList.remove('on');
    if (mode === 'hold') return;
    setTimeout(() => { busy = false; }, RISE_MS);
  }

  function greetSoon(delay) {
    setTimeout(() => { if (allowed()) show(); }, delay || 0);
  }

  window.greet = { show, hide, greetSoon, allowed };

  /* The chat view renders after the router runs, so the first greeting waits for the composer
     to exist rather than for a fixed delay. */
  function waitForComposer() {
    if (box() && document.getElementById('q')) { greetSoon(700); return; }
    let tries = 0;
    const tick = setInterval(() => {
      tries += 1;
      if (box() && document.getElementById('q')) {
        clearInterval(tick);
        greetSoon(700);
      } else if (tries > 40) {
        clearInterval(tick);
      }
    }, 120);
  }

  if (document.readyState === 'complete') waitForComposer();
  else window.addEventListener('load', waitForComposer);

  /* Coming back to a tab that has been left alone is a moment nobody is interrupted by. */
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) greetSoon(900);
  });

  /* Leaving the chat view stops a greeting in flight, so it cannot pop up over another page. */
  window.addEventListener('hashchange', () => {
    if (!box()) {
      clearTimeout(hideTimer);
      busy = false;
    }
  });
})();
