(() => {
  'use strict';
  const menu = document.getElementById('report-files');
  const trigger = document.getElementById('save-trigger');
  const panel = document.getElementById('download-panel');
  const web = document.getElementById('save-web');

  // Capture the unpopulated reader. A saved HTML only links to files alongside it.
  const saved = document.documentElement.cloneNode(true);
  saved.classList.remove('report-embedded');
  for (const link of saved.querySelectorAll('#download-panel a[href]')) {
    link.setAttribute('href', './' + encodeURIComponent(link.download));
  }
  web.href = '#';
  web.addEventListener('click', () => {
    const html = '<!doctype html>\n' + window.paperYYPortable(saved);
    const url = URL.createObjectURL(new Blob([html], {type: 'text/html;charset=utf-8'}));
    web.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  });

  function setOpen(open, restoreFocus = false) {
    trigger.setAttribute('aria-expanded', String(open));
    panel.hidden = !open;
    if (restoreFocus) trigger.focus({preventScroll: true});
  }
  trigger.addEventListener('click', () => setOpen(panel.hidden));
  panel.addEventListener('click', event => {
    if (event.target.closest('[download]')) setOpen(false, true);
  });
  document.addEventListener('click', event => {
    if (!panel.hidden && !menu.contains(event.target)) setOpen(false);
  });
  document.addEventListener('focusin', event => {
    if (!panel.hidden && !menu.contains(event.target) && event.target.matches(':focus-visible')) setOpen(false);
  });
  document.addEventListener('keydown', event => {
    if (!panel.hidden && event.key === 'Escape') setOpen(false, true);
  });
  window.addEventListener('pageshow', () => setOpen(false));
  window.addEventListener('message', event => {
    if (parent !== window && event.source === parent && event.data === 'paperyy:embed-report') {
      document.documentElement.classList.add('report-embedded');
    }
  });
})();
