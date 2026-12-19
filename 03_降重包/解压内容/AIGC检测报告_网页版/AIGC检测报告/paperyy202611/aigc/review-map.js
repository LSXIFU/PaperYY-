(() => {
  'use strict';

  function initialize() {
    const map = document.getElementById('review-map');
    const prose = document.querySelector('#reader-app .rr-prose');
    const overview = document.querySelector('#position-map .map-paint');
    if (!map || !prose || !overview?.childElementCount || map.dataset.ready) return;

    const paint = map.querySelector('.map-paint');
    const frame = map.querySelector('.review-window');
    const cursor = map.querySelector('.map-cursor');
    const mapWrap = document.getElementById('review-map-wrap');
    const tools = document.getElementById('review-tools');
    const reader = document.getElementById('reader');
    const sideResults = document.body.classList.contains('side-results');
    const header = document.querySelector('.masthead');
    const grades = { high: '高度疑似', medium: '中度疑似', low: '低度疑似', unchecked: '未参与检测' };
    const range = document.createRange();
    const pieces = [];
    let length = 0;
    for (const node of prose.querySelectorAll('.rr-fragment')) {
      const text = node.firstChild;
      const value = node.textContent;
      // Range offsets count UTF-16 units. The overview counts Unicode code points.
      let units = null;
      if (/[\uD800-\uDBFF][\uDC00-\uDFFF]/.test(value)) {
        units = [0];
        for (const character of value) units.push(units[units.length - 1] + character.length);
      }
      const size = units ? units.length - 1 : value.length;
      pieces.push({node, text, units, size, start: length, end: length + size, index: pieces.length});
      length += size;
    }
    const visiblePieces = pieces.filter(piece => piece.size);
    const assessed = visiblePieces.filter(piece => piece.node.dataset.level !== 'unchecked');
    if (!length || pieces.length !== overview.childElementCount) return;
    map.dataset.ready = 'true';
    paint.replaceChildren(...Array.from(overview.children, bar => bar.cloneNode(false)));
    if (assessed.length) {
      map.setAttribute('aria-valuemax', String(assessed.length));
    } else {
      map.setAttribute('role', 'img');
      for (const attr of ['tabindex', 'aria-valuemin', 'aria-valuenow', 'aria-describedby']) map.removeAttribute(attr);
    }

    let current = 0;
    let selected = null;
    let firstVisible = 0;
    let lastPosition = '';
    let scheduled = false;

    // Find the first entry meeting an ordered condition, or the length of the list.
    function lowerBound(count, matches) {
      let low = 0;
      let high = count;
      while (low < high) {
        const middle = Math.floor((low + high) / 2);
        if (matches(middle)) high = middle;
        else low = middle + 1;
      }
      return low;
    }

    function setCursor(index, show) {
      if (!assessed.length) return;
      const rank = Math.min(assessed.length - 1, lowerBound(assessed.length, i => assessed[i].index >= index));
      const piece = assessed[rank];
      current = piece.index;
      cursor.style.left = ((piece.start + piece.end) / 2 / length * 100) + '%';
      cursor.hidden = !show;
      map.setAttribute('aria-valuenow', String(rank + 1));
      const location = Math.round((piece.start + piece.end) / 2 / length * 100);
      map.setAttribute('aria-valuetext', '全文 ' + location + '%，' + grades[piece.node.dataset.level]);
    }
    setCursor(0, false);

    function textBoundary(piece, y, upperEdge) {
      const box = piece.node.getBoundingClientRect();
      if (y <= box.top) return 0;
      if (y >= box.bottom) return piece.size;
      // Intersect the actual lines, including wrapped fragments longer than one screen.
      return lowerBound(piece.size, offset => {
        const start = piece.units ? piece.units[offset] : offset;
        const end = piece.units ? piece.units[offset + 1] : offset + 1;
        range.setStart(piece.text, start);
        range.setEnd(piece.text, end);
        const bounds = range.getBoundingClientRect();
        return upperEdge ? bounds.bottom > y : bounds.top >= y;
      });
    }

    function updateViewport() {
      scheduled = false;
      const headerBottom = header?.getBoundingClientRect().bottom ?? 0;
      const reading = reader.getBoundingClientRect().top <= headerBottom + 2;
      const hideReaderMap = !sideResults && !reading && overview.getBoundingClientRect().bottom > headerBottom;
      if (mapWrap.hidden !== hideReaderMap) mapWrap.hidden = hideReaderMap;
      if (hideReaderMap) {
        frame.hidden = true;
        lastPosition = '';
        return;
      }
      const top = window.ReportReader.viewportTop();
      const bottom = window.ReportReader.viewportBottom();
      const paper = prose.getBoundingClientRect();
      if (paper.bottom <= top || paper.top >= bottom || top >= bottom) {
        frame.hidden = true;
        lastPosition = '';
        return;
      }
      const first = lowerBound(visiblePieces.length, i => visiblePieces[i].node.getBoundingClientRect().bottom > top);
      const after = lowerBound(visiblePieces.length, i => visiblePieces[i].node.getBoundingClientRect().top >= bottom);
      if (first >= after) { frame.hidden = true; return; }
      const start = visiblePieces[first];
      const end = visiblePieces[after - 1];
      const offset = textBoundary(start, top, true);
      const from = start.start + offset;
      const to = end.start + textBoundary(end, bottom, false);
      frame.style.left = (from / length * 100) + '%';
      frame.style.width = (Math.max(0, to - from) / length * 100) + '%';
      frame.hidden = false;
      firstVisible = start.index;
      if (selected === null && document.activeElement !== map) setCursor(firstVisible, false);

      // A glimpse of the reader below the overview must not replace a saved position.
      if (!reading) return;
      const position = start.index + '/' + offset;
      if (position === lastPosition) return;
      lastPosition = position;
      window.dispatchEvent(new CustomEvent('review:viewport', {detail: {
        index: start.index, offset: offset / start.size,
        textOffset: start.units ? start.units[offset] : offset
      }}));
    }

    function schedule() {
      if (scheduled) return;
      scheduled = true;
      requestAnimationFrame(updateViewport);
    }
    window.addEventListener('scroll', schedule, {passive: true});
    window.addEventListener('resize', schedule);
    if ('ResizeObserver' in window) {
      const observer = new ResizeObserver(schedule);
      observer.observe(prose);
      observer.observe(tools);
      if (header) observer.observe(header);
    }
    document.fonts?.ready.then(schedule);
    schedule();

    function locate(index) { window.ReportReader?.locate(index); }
    map.addEventListener('click', event => {
      if (!event.detail) { locate(current); return; }
      const bounds = paint.getBoundingClientRect();
      const target = Math.max(0, Math.min(length - 1, (event.clientX - bounds.left) / bounds.width * length));
      const index = lowerBound(pieces.length, i => pieces[i].end > target);
      locate(index);
    });
    map.addEventListener('focus', () => setCursor(selected ?? firstVisible, true));
    map.addEventListener('blur', () => setCursor(selected ?? firstVisible, selected !== null));
    map.addEventListener('keydown', event => {
      if (!assessed.length) return;
      let next = assessed.indexOf(pieces[current]);
      switch (event.key) {
        case 'Home': next = 0; break;
        case 'End': next = assessed.length - 1; break;
        case 'ArrowLeft': case 'ArrowDown': next--; break;
        case 'ArrowRight': case 'ArrowUp': next++; break;
        case 'Enter': case ' ': event.preventDefault(); locate(current); return;
        default: return;
      }
      event.preventDefault();
      setCursor(assessed[Math.max(0, Math.min(assessed.length - 1, next))].index, true);
    });
    window.addEventListener('report:select', event => {
      const index = event.detail.index;
      selected = Number.isInteger(index) && pieces[index] ? index : null;
      setCursor(selected ?? firstVisible, selected !== null);
      schedule();
    });
  }

  initialize();
  document.addEventListener('DOMContentLoaded', initialize, {once: true});
  window.addEventListener('review:ready', initialize, {once: true});
})();
