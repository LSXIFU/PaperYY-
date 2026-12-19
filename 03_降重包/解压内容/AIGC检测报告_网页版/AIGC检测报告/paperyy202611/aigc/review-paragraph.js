(() => {
  'use strict';

  const toggle = document.getElementById('paragraph-toggle');
  const panel = document.getElementById('paragraph-panel');
  const paint = document.getElementById('paragraph-paint');
  const label = document.getElementById('paragraph-label');
  const paragraphs = window.REPORT_DATA?.paragraphs;
  if (!toggle || !panel || !paint || !label || !paragraphs) return;

  const groupsByIndex = [];
  const grades = {high: '高度疑似', medium: '中度疑似', low: '低度疑似', unchecked: '未参与检测'};
  for (const paragraph of paragraphs) {
    const group = {pieces: [], length: 0};
    for (const part of paragraph.parts) {
      const index = groupsByIndex.length;
      groupsByIndex.push(group);
      const length = Array.from(part.text).length;
      if (!length) continue;
      group.pieces.push({part, index, start: group.length, length});
      group.length += length;
    }
  }
  let group = null;
  let selected = null;

  function render() {
    label.textContent = '本段共 ' + group.pieces.length + ' 个片段';
    const batch = document.createDocumentFragment();
    for (const {part, index, start, length} of group.pieces) {
      const assessed = part.level !== 'unchecked';
      const piece = document.createElement(assessed ? 'button' : 'span');
      piece.className = 'map-piece paragraph-piece';
      piece.dataset.level = part.level;
      piece.style.left = (start / group.length * 100) + '%';
      piece.style.width = (length / group.length * 100) + '%';
      if (assessed) {
        piece.type = 'button';
        piece.dataset.index = index;
        piece.setAttribute('aria-pressed', String(index === selected));
        piece.title = grades[part.level] + (part.score == null ? '' : ' · ' + part.score + '%');
        const excerpt = Array.from(part.text.trim()).slice(0, 24).join('');
        piece.setAttribute('aria-label', piece.title + '，定位原文 ' + excerpt);
      }
      batch.append(piece);
    }
    paint.replaceChildren(batch);
  }
  function setExpanded(open) {
    toggle.setAttribute('aria-expanded', String(open));
    panel.hidden = !open;
    if (open) render();
  }
  function select(index) {
    const nextGroup = Number.isInteger(index) ? groupsByIndex[index] : null;
    if (group !== nextGroup) {
      group = nextGroup;
      setExpanded(false);
    }
    selected = index;
    toggle.hidden = !group || group.pieces.length < 2;
    if (!panel.hidden) {
      for (const button of paint.querySelectorAll('button')) {
        button.setAttribute('aria-pressed', String(Number(button.dataset.index) === index));
      }
    }
  }
  toggle.addEventListener('click', () => setExpanded(panel.hidden));
  paint.addEventListener('click', event => {
    const button = event.target.closest('button[data-index]');
    if (button) window.ReportReader.locate(Number(button.dataset.index));
  });
  window.addEventListener('report:select', event => select(event.detail.index));
  const initial = document.querySelector('.rr-fragment[aria-pressed="true"]');
  select(initial ? Number(initial.dataset.index) : null);
})();
