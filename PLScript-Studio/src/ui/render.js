function variantC() {
  return flowSurface();
}
function paint(root = document) {
  icons(root);
  qa("[data-desc]", root).forEach(fitText);
  qa("[data-stack]",root).forEach(fitStack);
  helperSync();
  qa("[data-code]", root).forEach((x) => {
    fitCode(x);
    showIssue(x);
  });
  syncControls();
  renderPipe();
  cursorStatus();
  showSelectedTab();
}
function render(keep = false) {
  stopFlowPlay();
  if (variant !== "C") {
    wideFlow = false;
    document.body.classList.remove("reading");
  }
  clearPop();
  hideHints();
  const savedPosition = viewport.snapshot(),
    rail = $("railList").scrollTop;
  const key = document.activeElement?.dataset?.do;
  header();
  nav();
  $("railList").scrollTop = rail;
  $("main").innerHTML = { skill: variantA, batch: variantB, pipeline: variantC }[
    Views[variant].renderer
  ]();
  $("switch").innerHTML =
    tool("prev", "left", "上一个方案 · ←") +
    btn(
      "modes",
      "<b>" +
        variant +
        "</b>" +
        variantNames[variant] +
        '<span class="ticks">' +
        Object.keys(variantNames)
          .map((v) => '<i class="' + (v === variant ? "on" : "") + '"></i>')
          .join("") +
        "</span>",
      "center",
      "切换编辑视图",
    ) +
    tool("next", "right", "下一个方案 · →");
  paint();
  if (variant === "A") {
    updateDock();
    if (!keep && opened[docIndex]?.page === skillNow())
      q(".codeDesk").scrollTop = opened[docIndex].scroll;
  }
  if (keep) viewport.restore(savedPosition);
  layoutTabs();
  queueSliders();
  if (!keep && variant === "B") currentBatch();
  if (key && !(keep && savedPosition.action))
    qa("button[data-do]")
      .find((x) => x.dataset.do === key)
      ?.focus({ preventScroll: true });
}
function refreshTrial() {
  if (variant === "A") {
    cursorStatus();
    if (dock === "trial" || dock === "problems") updateDock();
    return;
  }
  if (variant === "C") currentEditor?.bind(inlineModel());
}
