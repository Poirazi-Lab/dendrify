document.addEventListener('DOMContentLoaded', () => {
  const nav = document.querySelector('.sy-head-links');
  if (!nav) return;
  const wide = matchMedia('(min-width: 768px)');
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const pill = document.createElement('span');
  pill.className = 'nav-pill';
  nav.prepend(pill);
  nav.classList.add('has-pill');
  const home = nav.querySelector('.link.current');

  if (HTMLScriptElement.supports && HTMLScriptElement.supports('speculationrules')) {
    const rules = document.createElement('script');
    rules.type = 'speculationrules';
    const light = '.sy-head-links a:not([href$="Dendrify_101.html"]), a.sy-head-brand:not([href^="#"])';
    rules.textContent = JSON.stringify({
      prefetch: [{ where: { selector_matches: '.sy-head-links a' }, eagerness: 'immediate' }],
      prerender: [
        { where: { selector_matches: light }, eagerness: 'immediate' },
        { where: { selector_matches: '.sy-head-links a[href$="Dendrify_101.html"]' }, eagerness: 'moderate' },
      ],
    });
    document.head.append(rules);
  }

  // The lens is 8 % larger than the link, like the magnified link it holds.
  const edges = (a, left, right) => {
    const dx = (right - left) * .04, dy = a.offsetHeight * .04;
    pill.style.top = a.offsetTop - dy + 'px';
    pill.style.height = a.offsetHeight + 2 * dy + 'px';
    pill.style.left = left - dx + 'px';
    pill.style.right = nav.clientWidth - right - dx + 'px';
  };
  const place = (li) => {
    if (!li) { pill.classList.remove('on'); return; }
    const a = li.querySelector('a');
    edges(a, a.offsetLeft, a.offsetLeft + a.offsetWidth);
    pill.classList.add('on');
  };
  const reset = () => {
    pill.classList.remove('ready', 'to-right', 'to-left');
    nav.querySelectorAll('.link.current').forEach((li) => li.classList.remove('current'));
    if (home) home.classList.add('current');
    place(home);
    requestAnimationFrame(() => requestAnimationFrame(() => pill.classList.add('ready')));
  };

  let moving = false;
  let go = 0;
  reset();
  document.fonts.ready.then(reset);
  addEventListener('resize', reset);
  const fit = new ResizeObserver(() => { if (!moving) reset(); });
  fit.observe(nav);
  nav.querySelectorAll('.link > a').forEach((a) => fit.observe(a));
  addEventListener('pageshow', (e) => { if (e.persisted) { clearTimeout(go); moving = false; reset(); } });

  nav.querySelectorAll('.link > a').forEach((a) => a.addEventListener('click', (e) => {
    const li = a.parentElement;
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (li === home && moving) {
      e.preventDefault();
      clearTimeout(go);
      moving = false;
      nav.querySelectorAll('.link.current').forEach((x) => x.classList.remove('current'));
      li.classList.add('current');
      place(li);
      return;
    }
    if (li === home || !wide.matches || still.matches) return;
    e.preventDefault();
    moving = true;
    if (!pill.classList.contains('on')) {
      const first = nav.querySelector('.link > a');
      pill.classList.remove('ready');
      edges(a, first.offsetLeft, first.offsetLeft);
      pill.getBoundingClientRect();
    }
    const right = a.offsetLeft > pill.offsetLeft;
    pill.classList.toggle('to-right', right);
    pill.classList.toggle('to-left', !right);
    requestAnimationFrame(() => {
      pill.classList.add('ready');
      nav.querySelectorAll('.link.current').forEach((x) => x.classList.remove('current'));
      li.classList.add('current');
      place(li);
    });
    clearTimeout(go);
    go = setTimeout(() => { location.href = a.href; }, 130);
  }));
});
