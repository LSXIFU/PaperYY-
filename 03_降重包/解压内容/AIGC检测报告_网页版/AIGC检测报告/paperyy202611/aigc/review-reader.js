(() => {
  'use strict';

  const report = window.REPORT_DATA;
  const byId = id => document.getElementById(id);
  const host = byId('reader-app');
  if (!host || !report) return;
  const labels = { high: '高度疑似', medium: '中度疑似', low: '低度疑似', unchecked: '未参与检测' };
  const level = byId('review-level');
  const result = byId('review-result');
  const position = byId('review-position');
  const previous = byId('review-prev');
  const next = byId('review-next');
  const close = byId('review-close');
  const resume = byId('review-resume');
  const tools = byId('review-tools');
  const reader = byId('reader');
  const sideResults = document.body.classList.contains('side-results');
  const sheetViewport = document.body.classList.contains('sheet-reader')
    ? window.matchMedia('(max-width: 760px), (max-width: 960px) and (max-height: 500px) and (pointer: coarse)') : null;
  const header = document.querySelector('.masthead');
  const readerLink = document.querySelector('.top-nav a[href="#reader"]');
  const groups = { all: [], high: [], medium: [], low: [] };
  const items = [];
  const spans = [];
  let selected = null;
  let leavingReader = false;
  let pendingPosition = null;
  let visiblePosition = null;
  let saveTimer;

  const article = document.createElement('article');
  article.className = 'rr-paper';
  article.setAttribute('aria-labelledby', 'reader-title');
  const prose = document.createElement('div');
  prose.className = 'rr-prose';
  prose.id = 'rr-prose';
  for (const paragraph of report.paragraphs) {
    // On narrow screens a result panel can be inserted between two fragments.
    const block = document.createElement(sideResults ? 'div' : 'p');
    if (sideResults) block.setAttribute('role', 'paragraph');
    block.className = 'rr-para';
    for (const part of paragraph.parts) {
      const index = items.length;
      const span = document.createElement('span');
      span.className = 'rr-fragment';
      span.dataset.index = index;
      span.dataset.level = part.level;
      span.textContent = part.text;
      span.title = window.ReportAigcColorHint(part);
      if (part.level !== 'unchecked') {
        span.tabIndex = 0;
        span.setAttribute('role', 'button');
        span.setAttribute('aria-controls', 'review-controls');
        span.setAttribute('aria-pressed', 'false');
        span.setAttribute('aria-description', span.title);
        groups[part.level].push(index);
        groups.all.push(index);
      }
      items.push(part);
      spans.push(span);
      block.append(span);
    }
    prose.append(block);
  }
  article.append(prose);
  host.replaceChildren(article);
  for (const option of level.options) option.disabled = !groups[option.value]?.length;

  const key = 'paperyy:reading:v1:' + (report.reportNo || report.title + '|' + report.time);
  let bookmark = null;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (saved && valid(saved.index)) {
      bookmark = {...saved, level: Object.hasOwn(groups, saved.level) ? saved.level : 'all',
        selected: selectable(saved.selected) ? saved.selected : null};
    }
  } catch { /* Offline or private browsing may disable local storage. */ }
  resume.hidden = !bookmark || (bookmark.index === 0 && !bookmark.textOffset && bookmark.selected === null);

  function valid(index) {
    return Number.isInteger(index) && index >= 0 && index < items.length;
  }
  function selectable(index) {
    return valid(index) && items[index].level !== 'unchecked';
  }
  function describe(part) {
    return labels[part.level] + (part.score == null ? '' : ' ' + part.score + '%');
  }
  function remember(index, textOffset, selectedIndex) {
    if (!valid(index)) return;
    const entry = { index, textOffset, selected: selectedIndex, level: level.value };
    if (bookmark && Object.keys(entry).every(field => entry[field] === bookmark[field])) return;
    bookmark = entry;
    resume.hidden = index === 0 && selectedIndex === null && textOffset === 0;
    try { localStorage.setItem(key, JSON.stringify(entry)); } catch { /* Keep the in-page bookmark. */ }
  }
  function cancelPosition() {
    clearTimeout(saveTimer);
    pendingPosition = null;
  }
  function commitPosition() {
    if (pendingPosition && !leavingReader) {
      remember(pendingPosition.index, pendingPosition.textOffset, selected);
    }
    cancelPosition();
  }

  function neighbor(direction) {
    const candidates = groups[level.value];
    if (selected === null) return undefined;
    return direction < 0
      ? candidates.findLast(index => index < selected)
      : candidates.find(index => index > selected);
  }
  function showResult(index) {
    if (selected !== null) spans[selected].setAttribute('aria-pressed', 'false');
    selected = index;
    const active = valid(index);
    byId('review-controls').dataset.selected = String(active);
    if (active) {
      spans[index].setAttribute('aria-pressed', 'true');
      result.dataset.level = items[index].level;
      result.textContent = describe(items[index]);
    } else {
      delete result.dataset.level;
      result.textContent = '点选原文查看片段分值';
    }
    const candidates = groups[level.value];
    const ordinal = candidates.indexOf(selected);
    position.hidden = ordinal < 0;
    position.textContent = ordinal < 0 ? '' : (ordinal + 1) + ' / ' + candidates.length;
    position.setAttribute('aria-label', ordinal < 0 ? '' : '第 ' + (ordinal + 1) + ' 处，共 ' + candidates.length + ' 处');
    const groupName = level.value === 'all' ? '片段' : labels[level.value] + '片段';
    previous.setAttribute('aria-label', '上一处' + groupName);
    next.setAttribute('aria-label', '下一处' + groupName);
    previous.title = previous.getAttribute('aria-label');
    next.title = next.getAttribute('aria-label');
    previous.disabled = neighbor(-1) === undefined;
    next.disabled = neighbor(1) === undefined;
    previous.hidden = next.hidden = close.hidden = !active;
    window.dispatchEvent(new CustomEvent('report:select', { detail: { index } }));
  }

  function readerHash() {
    if (!readerLink || location.hash === '#reader') return;
    try { history.pushState(null, '', '#reader'); } catch { /* Offline readers can restrict history. */ }
  }
  function viewportTop() {
    return Math.max(0, header?.getBoundingClientRect().bottom ?? 0,
      sideResults ? 0 : tools.getBoundingClientRect().bottom);
  }
  function viewportBottom() {
    const height = document.documentElement.clientHeight;
    // The sheet's layout height is stable while its entry transform is moving.
    return tools.getAttribute('aria-modal') === 'true' ? height - tools.offsetHeight : height;
  }
  function scrollToText(index, textOffset = 0) {
    const span = spans[index];
    if (sheetViewport?.matches && tools.getAttribute('aria-modal') === 'true' && !textOffset) {
      const bounds = span.getBoundingClientRect();
      // When the beginning is already readable above the sheet, keep the surrounding lines still.
      if (bounds.top >= 8 && bounds.top + Math.min(bounds.height, 56) <= viewportBottom() - 8) return;
    }
    span.scrollIntoView({ block: 'start', behavior: 'instant' });
    if (!(textOffset > 0) || !span.firstChild) return;
    const range = document.createRange();
    const start = Math.min(textOffset, span.textContent.length - 1);
    range.setStart(span.firstChild, start);
    range.setEnd(span.firstChild, start + 1);
    const remaining = range.getBoundingClientRect().top - viewportTop() - 8;
    window.scrollBy({ top: remaining, behavior: 'instant' });
  }
  function choose(index, scroll, focus) {
    if (!selectable(index)) return false;
    cancelPosition();
    leavingReader = false;
    const control = sideResults && tools.contains(document.activeElement) ? document.activeElement : null;
    if (level.value !== 'all' && level.value !== items[index].level) level.value = 'all';
    showResult(index);
    if (scroll) {
      readerHash();
      scrollToText(index);
    }
    if (focus && tools.getAttribute('aria-modal') !== 'true') spans[index].focus({ preventScroll: true });
    else if (control) {
      // The panel can move, and a navigation button may become disabled at the boundary.
      const target = control.disabled || control.hidden
        ? [next, previous, close].find(button => !button.disabled)
        : control;
      if (document.activeElement !== target) target.focus({ preventScroll: true });
    }
    if (!scroll && sheetViewport?.matches && visiblePosition && reader.getBoundingClientRect().top <= 2) {
      remember(visiblePosition.index, visiblePosition.textOffset, index);
    } else {
      remember(index, 0, index);
    }
    return true;
  }
  function reviewLevel(value, keepFocus = false) {
    if (!Object.hasOwn(groups, value) || !groups[value].length) return false;
    level.value = value;
    const target = value === 'all' && valid(selected) ? selected : groups[value][0];
    return choose(target, true, !keepFocus);
  }
  function dismiss() {
    if (selected === null) return;
    if (sheetViewport?.matches &&
        !window.dispatchEvent(new Event('report:beforedismiss', { cancelable:true }))) return;
    const index = selected;
    commitPosition();
    level.value = 'all';
    showResult(null);
    spans[index].focus({ preventScroll: true });
    remember(bookmark?.index ?? index, bookmark?.textOffset ?? 0, null);
  }
  previous.addEventListener('click', () => choose(neighbor(-1), true, false));
  next.addEventListener('click', () => choose(neighbor(1), true, false));
  close.addEventListener('click', dismiss);
  level.addEventListener('change', () => reviewLevel(level.value, true));
  prose.addEventListener('click', event => {
    const span = event.target.closest('.rr-fragment[role="button"]');
    if (span && !window.getSelection()?.toString()) choose(Number(span.dataset.index), false, false);
  });
  prose.addEventListener('keydown', event => {
    const span = event.target.closest('.rr-fragment[role="button"]');
    if (!span || !['Enter', ' '].includes(event.key)) return;
    event.preventDefault();
    choose(Number(span.dataset.index), false, false);
    if (tools.getAttribute('aria-modal') === 'true') return;
    const action = [next, previous, close].find(button => !button.disabled);
    action.focus({ preventScroll: !prose.contains(tools) });
  });
  reader.addEventListener('keydown', event => {
    if (event.key === 'Escape' && event.target !== level && selected !== null) dismiss();
  });

  function resumeReading() {
    if (!bookmark) return false;
    cancelPosition();
    leavingReader = false;
    const saved = bookmark;
    level.value = saved.level;
    // Restore the line first. A phone result dialog opens only after an explicit selection.
    showResult(!sheetViewport?.matches && valid(saved.selected) ? saved.selected : null);
    readerHash();
    scrollToText(saved.index, saved.textOffset);
    const bounds = selected !== null ? spans[selected].getBoundingClientRect() : null;
    const selectedInView = bounds && bounds.bottom > viewportTop() && bounds.top < window.innerHeight;
    spans[selectedInView ? selected : saved.index].focus({ preventScroll: true });
    return true;
  }
  resume.addEventListener('click', resumeReading);
  readerLink?.addEventListener('click', event => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    if (resumeReading()) event.preventDefault();
  });
  // Touch navigation can scroll through several fragments while focusing
  // a header link. Preserve the reading position throughout that transition.
  function protectBookmark(event) {
    if (event.target.closest('a[href="#overview"], a[href="#scope"]')) {
      leavingReader = true;
      cancelPosition();
    }
  }
  document.addEventListener('pointerdown', protectBookmark, true);
  document.addEventListener('click', protectBookmark, true);
  window.addEventListener('popstate', () => {
    leavingReader = ['#overview', '#scope'].includes(location.hash);
    if (leavingReader) cancelPosition();
  });
  window.addEventListener('scroll', () => {
    if (leavingReader && reader.getBoundingClientRect().top > (header?.getBoundingClientRect().bottom ?? 0) + 2) {
      leavingReader = false;
    }
  }, { passive: true });
  window.addEventListener('wheel', () => { leavingReader = false; }, { passive: true });
  window.addEventListener('touchmove', () => { leavingReader = false; }, { passive: true });
  window.addEventListener('review:viewport', event => {
    const { index, textOffset = 0 } = event.detail;
    if (leavingReader || !valid(index)) return;
    visiblePosition = { index, textOffset };
    if (index === 0 && !textOffset && selected === null && bookmark) return;
    // Save a settled reading position, with the chosen result independently of
    // the visible text. This also avoids writing to storage on every scroll frame.
    pendingPosition = visiblePosition;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(commitPosition, 220);
  });
  window.addEventListener('pagehide', commitPosition);
  window.addEventListener('paperyy:report-opening', () => {
    cancelPosition();
    leavingReader = false;
    visiblePosition = null;
    level.value = 'all';
    showResult(null);
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) commitPosition();
  });

  showResult(null);
  window.ReportReader = { locate: index => choose(index, true, true), reviewLevel, dismiss, viewportTop, viewportBottom, sheetViewport };
  window.dispatchEvent(new Event('review:ready'));
})();
