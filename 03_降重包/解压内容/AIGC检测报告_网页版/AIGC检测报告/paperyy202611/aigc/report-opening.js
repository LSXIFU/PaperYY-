(() => {
  'use strict';

  if ('scrollRestoration' in history) history.scrollRestoration = 'manual';

  function atReportOpening() {
    const hash = location.hash;
    if (!hash) return true;
    // Older shared links addressed a manuscript offset or a reader section.
    if (!/^#(?:reader|fragment|text)(?:$|[-_:=/]|\d)/i.test(hash)) return false;
    try {
      history.replaceState(history.state, '', location.href.split('#')[0]);
    } catch { /* Some embedded file viewers restrict URL changes. */ }
    return true;
  }

  function startAtTop() { window.scrollTo({top: 0, left: 0, behavior: 'instant'}); }

  if (atReportOpening()) startAtTop();
  window.addEventListener('pageshow', event => {
    if (event.persisted) window.dispatchEvent(new Event('paperyy:report-opening'));
    if (atReportOpening()) startAtTop();
  });
})();
