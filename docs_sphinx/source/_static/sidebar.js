document.addEventListener('DOMContentLoaded', () => {
  // Left sidebar: bring the current page into view. Shibuya does this with scrollIntoViewIfNeeded, which
  // Firefox lacks; there the standard call scrolls only the sidebar, as far as needed.
  const current = document.querySelector('.globaltoc a.current');
  if (current && !current.scrollIntoViewIfNeeded) current.scrollIntoView({ block: 'nearest' });

  // A thin line left of the section of the current page, from its caption to its last entry; it follows
  // the section when an entry opens or closes.
  const toc = document.querySelector('.globaltoc');
  const list = toc && toc.querySelector(':scope > ul.current');
  const caption = list && list.previousElementSibling;
  if (caption && caption.matches('p.caption')) {
    const line = document.createElement('span');
    line.className = 'section-line';
    line.setAttribute('aria-hidden', 'true');
    toc.append(line);
    const place = () => {
      const box = toc.getBoundingClientRect();
      const top = caption.querySelector('.caption-text').getBoundingClientRect().top - box.top;
      const bottom = list.getBoundingClientRect().bottom - box.top;
      line.style.top = top + 'px';
      line.style.height = bottom - top + 'px';
    };
    place();
    new ResizeObserver(place).observe(list);
  }

  // Hide the sidebar scrollbar in the picture of the page being left (custom.css).
  const side = document.querySelector('.sy-lside');
  if (side) {
    addEventListener('pageswap', () => side.classList.add('leaving'));
    addEventListener('pageshow', () => side.classList.remove('leaving'));
  }

  // Section captions are links to the same page as the top-bar link with the same title. A plain click
  // clicks that top-bar link, so it behaves the same (nav-pill.js); other clicks (new tab) use the href.
  const top = new Map([...document.querySelectorAll('.sy-head-links .link > a')]
    .map((a) => [a.textContent.trim().toLowerCase(), a]));
  document.querySelectorAll('.globaltoc > p.caption > .caption-text').forEach((span) => {
    const link = top.get(span.textContent.trim().toLowerCase());
    if (!link) return;
    const a = document.createElement('a');
    a.href = link.href;
    a.textContent = span.textContent;
    span.replaceChildren(a);
    a.addEventListener('click', (e) => {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      link.click();
    });
  });
});
