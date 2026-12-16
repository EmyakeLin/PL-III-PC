// One viewport policy for every in-place edit. Navigation uses a new viewport.
const viewport = (() => {
  const reserve = new WeakMap();
  let origin;
  function from(control, run) {
    const previous = origin;
    origin = control;
    try {
      return run();
    } finally {
      origin = previous;
    }
  }
  function setPosition(panel, wanted) {
    if (!panel) return;
    const y = Math.max(0, wanted);
    let pad = reserve.get(panel);
    if (!pad && y <= panel.scrollHeight - panel.clientHeight) {
      panel.scrollTop = y;
      return;
    }
    if (!pad) {
      pad = document.createElement("div");
      pad.setAttribute("aria-hidden", "true");
      pad.dataset.reserve = "";
      pad.style.cssText = "display:block;flex:none;width:1px;pointer-events:none;overflow-anchor:none";
      panel.append(pad);
      reserve.set(panel, pad);
      panel.addEventListener(
        "scroll",
        () => {
          if (!pad.isConnected || !pad.offsetHeight) return;
          const natural = panel.scrollHeight - panel.clientHeight - pad.offsetHeight;
          const amount = reserveHeight(panel.scrollTop, natural);
          if (amount < pad.offsetHeight) pad.style.height = amount + "px";
        },
        { passive: true },
      );
    }
    // A short panel reports scrollHeight >= clientHeight. Measure the actual deficit.
    if (y > 0 && panel.scrollHeight === panel.clientHeight) pad.style.height = panel.clientHeight + "px";
    const natural = panel.scrollHeight - panel.clientHeight - pad.offsetHeight;
    pad.style.height = reserveHeight(y, natural) + "px";
    panel.scrollTop = y;
  }
  function snapshot(source = origin || document.activeElement) {
    const panel = q(".desk,.matrix");
    const anchor = source?.closest?.("[data-do],[data-code],[data-desc],[data-num]");
    const valid = panel?.contains(anchor);
    return {
      top: panel?.scrollTop || 0,
      element: valid ? anchor : null,
      action: valid ? anchor.dataset.do : "",
      line: anchor?.closest("[data-loc]")?.dataset.loc,
      block: anchor?.closest("[data-block]")?.dataset.block,
      project: anchor?.closest("[data-project]")?.dataset.project,
      clientY: valid ? anchor.getBoundingClientRect().top : null,
    };
  }
  function restore(saved) {
    const panel = q(".desk,.matrix");
    if (!panel) return;
    const owner = saved.line
      ? '[data-loc="' + saved.line + '"]'
      : [
          saved.project && '[data-project="' + saved.project + '"]',
          saved.block && '[data-block="' + saved.block + '"]',
        ]
          .filter(Boolean)
          .join(" ");
    const region = owner ? q(owner, panel) : panel;
    const el = panel.contains(saved.element)
      ? saved.element
      : region && saved.action
        ? actBtn(saved.action, region)
        : null;
    const clientY = el?.getClientRects().length ? el.getBoundingClientRect().top : null;
    setPosition(panel, readingPosition(saved, panel.scrollTop, clientY));
    if (el && el !== saved.element && el !== document.activeElement) el.focus({ preventScroll: true });
  }
  // Use the same transaction for updates to a section and replacements of the entire desk.
  function preserve(update, source) {
    const saved = snapshot(source);
    try {
      return update();
    } finally {
      restore(saved);
      queueSliders();
    }
  }
  return Object.freeze({ from, snapshot, restore, preserve });
})();
