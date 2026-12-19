(() => {
  'use strict';

  const byId = id => document.getElementById(id);
  const dock = byId('result-dock');
  const panel = byId('review-tools');
  const backdrop = byId('sheet-backdrop');
  const grip = byId('sheet-grip');
  if (!panel || !dock || !backdrop || !grip || !window.ReportReader) return;

  const reader = window.ReportReader;
  const fragments = Array.from(byId('reader-app').querySelectorAll('.rr-fragment'));
  const parts = window.REPORT_DATA.paragraphs.flatMap(paragraph => paragraph.parts);
  const gradeNames = new Map(Array.from(byId('review-level').options, option => [option.value, option.textContent]));
  const start = byId('review-start');
  const close = byId('review-close');
  const returnToText = byId('review-return');
  const narrow = reader.sheetViewport;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const isolated = new Set();
  let selected = null;
  let drag = null;
  let closingTransition = null;

  const firstAssessed = parts.findIndex(part => part.level !== 'unchecked');
  if (firstAssessed === -1) byId('detail-empty').textContent = '全文未参与检测，没有可查看的片段结果。';
  if (firstAssessed > 0) {
    start.hidden = false;
    start.addEventListener('click', () => reader.locate(firstAssessed));
  }
  returnToText.addEventListener('click', () => {
    if (selected) reader.locate(Number(selected.dataset.index));
  });
  const visibility = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (entry.target === selected) returnToText.hidden = narrow.matches || entry.isIntersecting;
    }
  });

  function clearDrag() {
    const pointer = drag?.id;
    drag = null;
    if (pointer != null && grip.hasPointerCapture(pointer)) grip.releasePointerCapture(pointer);
    delete panel.dataset.dragging;
    panel.style.removeProperty('--sheet-drag');
    dock.style.removeProperty('--sheet-shade');
  }

  function openSheet() {
    if (panel.dataset.sheetState === 'open') return;
    closingTransition = null;
    panel.hidden = backdrop.hidden = false;
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-modal', 'true');
    document.body.classList.add('sheet-open');
    panel.querySelector('.sheet-content').scrollTop = 0;
    const focused = document.activeElement;
    if (!panel.contains(focused) || !focused.getClientRects().length) close.focus({preventScroll:true});

    // Inert the siblings along the path to the document, never the dialog's ancestors.
    for (let branch = dock; branch !== document.body; branch = branch.parentElement) {
      for (const sibling of branch.parentElement.children) {
        if (sibling !== branch && sibling instanceof HTMLElement && !sibling.inert) {
          sibling.inert = true;
          isolated.add(sibling);
        }
      }
    }
    panel.getBoundingClientRect(); // Establish the offscreen starting position after unhiding.
    panel.dataset.sheetState = 'open';
  }

  function releaseSheet() {
    closingTransition = null;
    clearDrag();
    delete panel.dataset.sheetState;
    panel.removeAttribute('aria-modal');
    panel.removeAttribute('role');
    panel.hidden = narrow.matches;
    backdrop.hidden = true;
    for (const element of isolated) element.inert = false;
    isolated.clear();
    document.body.classList.remove('sheet-open');
  }

  function finishClose() {
    releaseSheet();
    reader.dismiss();
  }
  window.addEventListener('report:beforedismiss', event => {
    if (!panel.dataset.sheetState) return;
    event.preventDefault();
    if (panel.dataset.sheetState === 'closing') return;
    panel.dataset.sheetState = 'closing';
    clearDrag();
    // Keep both the selected result and the modal background intact until the sheet exits.
    const transition = panel.getAnimations().find(animation => animation.transitionProperty === 'transform');
    if (reducedMotion.matches || !transition) {
      finishClose();
      return;
    }
    closingTransition = transition;
    const complete = () => {
      if (closingTransition === transition) finishClose();
    };
    transition.finished.then(complete, complete);
  });
  backdrop.addEventListener('click', () => reader.dismiss());

  document.addEventListener('keydown', event => {
    const state = panel.dataset.sheetState;
    if (!state) return;
    if (event.key === 'Escape' || state === 'closing') {
      event.preventDefault();
      event.stopPropagation();
      if (event.key === 'Escape') reader.dismiss();
      return;
    }
    if (event.key !== 'Tab') return;
    const controls = Array.from(panel.querySelectorAll('button, select, [tabindex]'))
      .filter(element => element.tabIndex >= 0 && !element.disabled && element.getClientRects().length);
    const first = controls[0] || panel;
    const last = controls.at(-1) || panel;
    const active = document.activeElement;
    if (!panel.contains(active) || active === (event.shiftKey ? first : last)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus({preventScroll:true});
    }
  }, true);
  panel.addEventListener('click', event => {
    if (panel.dataset.sheetState === 'closing') {
      event.preventDefault();
      event.stopPropagation();
    }
  }, true);

  grip.addEventListener('pointerdown', event => {
    if (drag || !event.isPrimary || event.button !== 0 || panel.dataset.sheetState !== 'open') return;
    // Catch the sheet where it is, including halfway through its entrance or a snap back.
    const offset = Math.max(0, new DOMMatrixReadOnly(getComputedStyle(panel).transform).m42);
    drag = {id:event.pointerId, y:event.clientY, start:event.timeStamp, height:panel.offsetHeight, offset};
    panel.style.setProperty('--sheet-drag', offset + 'px');
    panel.dataset.dragging = '';
    grip.setPointerCapture(event.pointerId);
  });
  grip.addEventListener('pointermove', event => {
    if (drag?.id !== event.pointerId) return;
    const distance = Math.max(0, Math.min(drag.height, drag.offset + event.clientY - drag.y));
    panel.style.setProperty('--sheet-drag', distance + 'px');
    dock.style.setProperty('--sheet-shade', String(1 - distance / drag.height));
  });
  grip.addEventListener('pointerup', event => {
    if (drag?.id !== event.pointerId) return;
    const distance = event.clientY - drag.y;
    const speed = distance / Math.max(1, event.timeStamp - drag.start);
    if (distance >= Math.min(96, drag.height * .24) || (distance > 32 && speed > .6)) reader.dismiss();
    else clearDrag();
  });
  grip.addEventListener('lostpointercapture', event => {
    if (drag?.id === event.pointerId) clearDrag();
  });
  grip.addEventListener('pointercancel', clearDrag);

  function render(index) {
    visibility.disconnect();
    selected = fragments[index] || null;
    returnToText.hidden = true;
    byId('detail-body').hidden = !selected;
    byId('detail-empty').hidden = Boolean(selected);
    if (selected) {
      const part = parts[index];
      const chars = Array.from(part.text);
      const preview = Array.from(part.text.trim());
      panel.dataset.level = part.level;
      byId('detail-level').textContent = gradeNames.get(part.level);
      const hasScore = part.level !== 'unchecked' && part.score != null;
      byId('detail-score-row').hidden = !hasScore;
      byId('detail-score').textContent = hasScore ? part.score + '%' : '';
      byId('detail-length').textContent = chars.length.toLocaleString('zh-CN') + ' 字符';
      byId('detail-context').textContent = preview.slice(0, 55).join('') + (preview.length > 55 ? '…' : '');
      if (!narrow.matches) visibility.observe(selected);
    } else {
      delete panel.dataset.level;
    }
    if (narrow.matches && selected) openSheet();
    else releaseSheet();
  }

  narrow.addEventListener('change', () => {
    if (panel.dataset.sheetState === 'closing') finishClose();
    else render(selected ? Number(selected.dataset.index) : null);
  });
  window.addEventListener('report:select', event => render(event.detail.index));
  const current = fragments.find(fragment => fragment.getAttribute('aria-pressed') === 'true');
  render(current ? Number(current.dataset.index) : null);
})();
