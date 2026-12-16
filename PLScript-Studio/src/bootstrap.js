document.addEventListener("keydown", (ev) => {
  if (ev.altKey || ev.metaKey || ev.ctrlKey) return;
  const b = ev.target.closest?.(
    '.flowDesk .slots [data-do^="die:"],.flowDesk .rules [data-do^="entry:"]',
  );
  if (!b) return;
  const tabs = qa('[data-do^="die:"],[data-do^="entry:"]', b.parentElement);
  const idx = tabs.indexOf(b),
    next = { Home: 0, End: tabs.length - 1, ArrowLeft: idx - 1, ArrowRight: idx + 1 }[ev.key];
  if (next == null) return;
  ev.preventDefault();
  const to = tabs[clamp(next, 0, tabs.length - 1)],
    name = to.dataset.do;
  to.click();
  actBtn(name)?.focus({ preventScroll: true });
});
observeSurface(document);

window.addEventListener("resize", () => {
  if (cloud && !cloud.loaded) return;
  layoutTabs();
  queueSliders();
  if (innerWidth > 830) toggleRail(false);
  clearPop();
  hideHints();
  paint();
});
if (cloud) cloud.open();
else render();
