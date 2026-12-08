document.addEventListener('DOMContentLoaded', () => {
  const button = document.querySelector('.theme-toggle');
  if (!button) return;
  const root = document.documentElement;
  const sync = () => button.setAttribute('aria-checked', String(root.classList.contains('dark')));
  sync();
  new MutationObserver(sync).observe(root, { attributes: true, attributeFilter: ['class'] });
  button.addEventListener('click', () => {
    const mode = root.classList.contains('dark') ? 'light' : 'dark';
    setColorMode(mode);
    sync();
    try { localStorage._theme = mode; } catch (e) {}
  });
});
