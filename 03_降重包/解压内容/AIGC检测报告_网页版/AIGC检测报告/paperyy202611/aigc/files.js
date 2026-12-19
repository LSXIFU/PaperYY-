(() => {
  'use strict';
  window.REPORT_DATA = JSON.parse(document.getElementById('report-data').textContent);
  // Old reports still reference this file directly. The new panel handles its own downloads.
  if (document.getElementById('download-panel')) return;
  const pdf = document.getElementById('pdf-download');
  const web = document.getElementById('save-web');

  // Save the original unrendered page, without a signed PDF URL or a populated second copy of the manuscript.
  const onlineHref = pdf && pdf.getAttribute('href');
  if (pdf) pdf.setAttribute('href', './' + encodeURIComponent(pdf.download));
  const saved = document.documentElement.cloneNode(true);
  if (pdf) pdf.setAttribute('href', onlineHref);
  web.addEventListener('click', () => {
    const html = window.paperYYPortable(saved);
    const url = URL.createObjectURL(new Blob(['<!doctype html>\n', html], {type:'text/html;charset=utf-8'}));
    web.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  });

  window.addEventListener('message', event => {
    if (window.parent !== window && event.source === window.parent && event.data === 'paperyy:embed-report') {
      document.documentElement.classList.add('report-embedded');
    }
  });
})();
