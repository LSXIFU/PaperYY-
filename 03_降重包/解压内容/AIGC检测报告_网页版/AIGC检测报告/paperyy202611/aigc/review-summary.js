(() => {
  'use strict';

  const totals = new Map();
  for (const paragraph of window.REPORT_DATA.paragraphs) {
    for (const part of paragraph.parts) {
      totals.set(part.level, (totals.get(part.level) || 0) + 1);
    }
  }

  const metrics = document.getElementById('metrics');
  const isTable = metrics.tagName === 'TBODY';
  for (const group of metrics.children) {
    const [label, value] = group.children;
    const level = label.querySelector('.swatch').dataset.level;
    const count = totals.get(level) || 0;
    const actions = isTable ? group.insertCell() : value;
    if (level === 'unchecked') {
      const total = document.createElement('span');
      total.className = 'grade-total';
      total.textContent = count + ' 处';
      actions.append(total);
      continue;
    }
    const browse = document.createElement('button');
    browse.type = 'button';
    browse.className = 'grade-jump';
    browse.dataset.level = level;
    browse.disabled = !count;
    browse.textContent = count + ' 处';
    browse.setAttribute('aria-label', label.textContent + '，占全文 ' + value.textContent + '，查看 ' + count + ' 处原文');
    browse.addEventListener('click', () => window.ReportReader.reviewLevel(level));
    actions.append(browse);
    if (isTable && count) {
      group.addEventListener('click', event => {
        if (!event.target.closest('button') && !window.getSelection()?.toString()) browse.click();
      });
    }
  }
  const unchecked = document.getElementById('unassessed-count');
  if (unchecked) unchecked.textContent = totals.get('unchecked') || 0;

  const runningTitle = document.getElementById('running-title');
  const title = document.getElementById('doc-title');
  if (title.matches('h1') && typeof Intl.Segmenter === 'function') {
    const content = document.createDocumentFragment();
    const words = new Intl.Segmenter('zh-CN', {granularity:'word'}).segment(title.textContent);
    for (const {segment} of words) {
      if (/^\p{Script=Han}{2,10}$/u.test(segment)) {
        const word = document.createElement('span');
        word.className = 'title-word';
        word.textContent = segment;
        content.append(word);
      } else {
        content.append(segment);
      }
    }
    title.replaceChildren(content);
  }
  const header = document.querySelector('.masthead');
  if (runningTitle && header && 'IntersectionObserver' in window) {
    runningTitle.textContent = title.textContent;
    new IntersectionObserver(entries => {
      runningTitle.hidden = entries[0].boundingClientRect.bottom > header.offsetHeight;
    }, {rootMargin: '-' + header.offsetHeight + 'px 0px 0px 0px'}).observe(title);
  }

  const copy = document.getElementById('copy-report-no');
  if (copy) {
    const number = document.getElementById('report-no');
    const status = document.getElementById('copy-status');
    let reset;
    copy.addEventListener('click', async () => {
      let copied = false;
      try {
        await navigator.clipboard.writeText(number.textContent);
        copied = true;
      } catch {
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(number);
        selection.removeAllRanges();
        selection.addRange(range);
        try { copied = document.execCommand('copy'); } catch { /* The number remains selected. */ }
        if (copied) selection.removeAllRanges();
      }
      status.textContent = copied ? '编号已复制' : '已选中编号，可手动复制';
      clearTimeout(reset);
      reset = setTimeout(() => { status.textContent = ''; }, 2200);
    });
  }

  const note = document.getElementById('score-note');
  document.addEventListener('click', event => {
    if (note.open && !note.contains(event.target)) note.open = false;
  });
  document.addEventListener('keydown', event => {
    if (note.open && event.key === 'Escape') {
      note.open = false;
      note.querySelector('summary').focus();
    }
  });
})();
