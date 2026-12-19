(() => {
  "use strict";
  const report = window.REPORT_DATA;
  const byId = id => document.getElementById(id);
  const labels = { high: "高度疑似", medium: "中度疑似", low: "低度疑似", unchecked: "未参与检测" };
  const colorMeanings = {
    high: "红色文字为高度疑似 AIGC", medium: "橙色文字为中度疑似 AIGC",
    low: "绿色文字为低度疑似 AIGC", unchecked: "灰色文字未参与检测"
  };
  window.ReportAigcColorHint = part => {
    const meaning = colorMeanings[part.level];
    return part.level !== "unchecked" && part.score != null
      ? meaning + "，片段疑似度 " + part.score + "%" : meaning;
  };
  const count = new Intl.NumberFormat("zh-CN");
  const pieces = [];
  let length = 0;
  for (const paragraph of report.paragraphs) {
    for (const part of paragraph.parts) {
      const start = length;
      length += Array.from(part.text).length;
      pieces.push({start, end: length, level: part.level, score: part.score});
    }
  }

  document.title = report.title + " · AIGC 检测报告 · PaperYY";
  byId("doc-title").textContent = report.title;
  byId("report-no").textContent = report.reportNo;
  byId("report-time").textContent = report.time;
  byId("report-time").dateTime = report.time.replace(" ", "T") + "+08:00";
  byId("manuscript-stats").textContent = count.format(report.wordCount) + " 字 · " +
    count.format(report.paragraphCount) + " 段 · " + count.format(report.sentenceCount) + " 句";
  byId("overall-score").textContent = report.score;
  byId("assessed-count").textContent = pieces.filter(p => p.level !== "unchecked").length;
  const metricHead = byId("metric-labels");
  const metrics = byId("metrics");
  const rowTable = metrics.tagName === "TBODY";
  for (const [level, label] of Object.entries(labels)) {
    const term = document.createElement(metricHead || rowTable ? "th" : "dt");
    term.title = colorMeanings[level];
    term.setAttribute("aria-description", colorMeanings[level]);
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.dataset.level = level;
    term.append(swatch, label);
    const val = document.createElement(metricHead || rowTable ? "td" : "dd");
    const unit = document.createElement("span");
    unit.className = "percent";
    unit.textContent = "%";
    val.append(String(report[level]), unit);
    if (metricHead) {
      term.scope = "col";
      metricHead.append(term);
      metrics.append(val);
    } else {
      const entry = document.createElement(rowTable ? "tr" : "div");
      if (rowTable) term.scope = "row";
      entry.append(term, val);
      metrics.append(entry);
    }
  }
  byId("model-count").textContent = report.models.length + " 个模型";
  for (const model of report.models) {
    const li = document.createElement("li");
    li.textContent = model;
    byId("models").append(li);
  }

  const map = byId("position-map");
  const paint = map.querySelector(".map-paint");
  const cursor = map.querySelector(".map-cursor");
  const tip = byId("map-tip");
  const batch = document.createDocumentFragment();
  pieces.forEach((part, index) => {
    const bar = document.createElement("span");
    bar.className = "map-piece";
    bar.dataset.level = part.level;
    bar.dataset.index = index;
    bar.style.left = (100 * part.start / length) + "%";
    bar.style.width = (100 * (part.end - part.start) / length) + "%";
    batch.append(bar);
  });
  paint.append(batch);
  const assessed = pieces.map((part, index) => part.level === "unchecked" ? -1 : index)
    .filter(index => index >= 0);
  let current = assessed[0];
  let selection = null;
  let keyboardFocus = false;

  function description(part) {
    return labels[part.level] + (part.score == null ? "" : " " + part.score + "%");
  }
  function show(index, tooltip) {
    current = index;
    const part = pieces[index];
    const middle = (part.start + part.end) / (2 * length);
    cursor.style.left = (middle * 100) + "%";
    cursor.hidden = false;
    tip.textContent = description(part);
    map.setAttribute("aria-valuenow", String(assessed.indexOf(index) + 1));
    map.setAttribute("aria-valuetext", tip.textContent);
    tip.hidden = !tooltip;
    if (tooltip) {
      const half = tip.offsetWidth / 2;
      tip.style.left = Math.max(half, Math.min(map.clientWidth - half, middle * map.clientWidth)) + "px";
    }
  }
  function rest() {
    if (keyboardFocus) return;
    if (selection !== null) show(selection, false);
    else { cursor.hidden = true; tip.hidden = true; }
  }
  function at(clientX) {
    const rect = map.getBoundingClientRect();
    const seek = (clientX - rect.left) / rect.width * length;
    const index = pieces.findIndex(part => part.end > seek);
    return index < 0 ? pieces.length - 1 : index;
  }
  function locate(index) {
    if (!pieces[index] || pieces[index].level === "unchecked") return;
    keyboardFocus = false;
    show(index, false);
    window.ReportReader.locate(index);
  }
  if (assessed.length) {
    map.setAttribute("aria-valuemax", assessed.length);
    map.setAttribute("aria-valuetext", description(pieces[current]));
  } else {
    map.setAttribute("role", "img");
    const hint = map.closest(".folio-map")?.querySelector(".map-hint");
    if (hint) hint.textContent = "全文未参与检测";
    for (const attr of ["tabindex", "aria-valuemin", "aria-valuenow", "aria-valuemax", "aria-describedby"]) {
      map.removeAttribute(attr);
    }
  }
  map.addEventListener("pointermove", event => {
    if (event.pointerType === "touch") return;
    const index = at(event.clientX);
    if (pieces[index] && pieces[index].level !== "unchecked") show(index, true);
    else rest();
  });
  map.addEventListener("pointerleave", rest);
  map.addEventListener("click", event => locate(event.detail ? at(event.clientX) : current));
  map.addEventListener("focus", () => {
    keyboardFocus = map.matches(":focus-visible");
    if (keyboardFocus && current != null) show(selection ?? current, true);
  });
  map.addEventListener("blur", () => { keyboardFocus = false; rest(); });
  map.addEventListener("keydown", event => {
    const keys = ["ArrowRight","ArrowLeft","ArrowUp","ArrowDown","Home","End","Enter"," "];
    if (!keys.includes(event.key) || !assessed.length) return;
    event.preventDefault();
    if (event.key === "Enter" || event.key === " ") { locate(current); return; }
    keyboardFocus = true;
    let next = assessed.indexOf(current);
    if (event.key === "Home") next = 0;
    else if (event.key === "End") next = assessed.length - 1;
    else next += ["ArrowRight","ArrowUp"].includes(event.key) ? 1 : -1;
    show(assessed[Math.max(0, Math.min(next, assessed.length - 1))], true);
  });
  window.addEventListener("report:select", event => {
    const index = event.detail.index;
    selection = assessed.includes(index) ? index : null;
    keyboardFocus = false;
    rest();
  });

  // A browser may redirect a touch beside a button onto that button. Use the actual text under the finger.
  const proseHost = byId("reader-app");
  let touchFragment;
  proseHost.addEventListener("pointerdown", event => {
    touchFragment = event.pointerType === "touch"
      ? document.elementFromPoint(event.clientX, event.clientY)?.closest(".rr-fragment") ?? null
      : undefined;
  }, {passive: true});
  proseHost.addEventListener("pointercancel", () => { touchFragment = undefined; });
  proseHost.addEventListener("click", event => {
    const fragment = touchFragment;
    touchFragment = undefined;
    if (!event.detail || fragment === undefined || event.target.closest(".rr-fragment") === fragment) return;
    event.preventDefault();
    event.stopPropagation();
    if (fragment?.matches('[role="button"]') && proseHost.contains(fragment)) fragment.click();
  }, {capture: true});

  const scope = byId("scope");
  function expandScope() { if (location.hash === "#scope") scope.open = true; }
  expandScope();
  addEventListener("hashchange", expandScope);

  // Earlier report layouts have a persistent section menu.
  const header = document.querySelector(".masthead");
  const links = Array.from(document.querySelectorAll(".top-nav a"));
  if (!header || !links.length) return;
  const reader = byId("reader");
  function syncNavigation() {
    const top = header.getBoundingClientRect().bottom + 40;
    let active = "#overview";
    if (reader.getBoundingClientRect().top <= top) active = "#reader";
    else if (scope.open && scope.getBoundingClientRect().top <= top) active = "#scope";
    for (const link of links) {
      if (link.hash === active) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }
  links.find(link => link.hash === "#scope")?.addEventListener("click", () => { scope.open = true; });
  let scheduled = false;
  function scheduleSync() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(() => { syncNavigation(); scheduled = false; });
  }
  addEventListener("scroll", scheduleSync, {passive:true});
  addEventListener("resize", scheduleSync);
  addEventListener("hashchange", scheduleSync);
  scope.addEventListener("toggle", scheduleSync);
  scheduleSync();
})();
