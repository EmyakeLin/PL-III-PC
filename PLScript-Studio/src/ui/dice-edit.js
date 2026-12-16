const actBtn = (act, root = document) => q('[data-do="' + CSS.escape(act) + '"]', root);
function syncControls() {
  const lock = (id, off) => {
    const b = actBtn(id);
    if (b) b.disabled = !!off;
  };
  lock("dieLeft", sel.d <= 0);
  lock("dieRight", sel.d >= skillNow().dice.length - 1);
  lock("entryLeft", sel.e === 0);
  lock("entryRight", sel.e === place().entries.length - 1);
  for (const item of qa("#railList .item")) {
    if (item.classList.contains("pick")) item.setAttribute("aria-current", "true");
  }
}
function markDie(d) {
  // Authored face text is an explicit override. Keep it until the author edits it.
  if (d?.printed_text != null) d.printPrevious = d.printed_text;
}
function savePart(part) {
  delete part.original;
}
function refreshDice() {
  return viewport.preserve(refreshDiceContent);
}
function refreshDiceContent() {
  if (variant === "B") {
    const wasOpen = !!$("batchDice");
    render(true);
    if (wasOpen) editBatchDie();
    return;
  }
  if (variant === "A") {
    const row = q(".docBlock.isBlock");
    if (row && sel.d >= 0) {
      const fields = qa("[data-code]", row).map((x) => [x.scrollLeft, x.scrollTop]);
      let count = 0;
      for (let item of qa(".docBlock")) {
        if (item === row) break;
        count += qa(".docLine", item).length;
      }
      row.outerHTML = docBlock(place(), sel.d, { n: count });
      let rep = q(".docBlock.isBlock");
      icons(rep);
      qa("[data-desc]", rep).forEach(fitText);
      qa("[data-code]", rep).forEach((x, n) => {
        fitCode(x);
        showIssue(x);
        if (fields[n]) {
          x.scrollLeft = fields[n][0];
          x.scrollTop = fields[n][1];
          sync(x);
        }
      });
    }
    updateDock();
    cursorStatus();
    return;
  }
  const zone = $("diceZone");
  if (!zone) return;
  zone.innerHTML = variant === "C" ? flowDice() : dieTabs() + diceConfig();
  icons(zone);
  syncControls();
  layoutTabs();
  queueSliders();
}
function modifyDie(fn, print = true) {
  remember();
  const d = place();
  fn(d);
  if (print) markDie(d);
  refreshDice();
}
function displayNumber(k, v) {
  let x = numEl(k);
  if (!x) return;
  x.textContent = v;
  x.setAttribute("aria-valuenow", v);
  if (x.closest(".nudge")) {
    x.previousElementSibling.disabled = v <= Number(x.dataset.min);
    x.nextElementSibling.disabled = v >= Number(x.dataset.max);
  }
}
function editPrinted() {
  const d = place();
  sheet(
    "骰子卡面原文",
    note("这段文字会覆盖游戏自动显示的骰面。留空则按当前配置展示。") +
      '<textarea name="v" class="field">' +
      esc(d.printed_text ?? d.printPrevious ?? "") +
      "</textarea>",
    (o) =>
      modifyDie((d) => {
        delete d.printPrevious;
        delete d.printed_text;
        if (o.v.trim()) d.printed_text = o.v.trim();
      }, false),
    "保存",
  );
}
function openNumber(x) {
  if (q(".inlineNumber")) return;
  const k = x.dataset.num,
    el = document.createElement("input");
  el.className = "inlineNumber";
  el.inputMode = k === "multiplier" || k.startsWith("at") ? "decimal" : "numeric";
  el.value = x.textContent;
  el.setAttribute("aria-label", x.getAttribute("aria-label"));
  const rect = x.getBoundingClientRect();
  el.style.width = Math.max(33, rect.width) + "px";
  el.style.left = rect.left + (rect.width - Math.max(33, rect.width)) / 2 + "px";
  el.style.top = rect.top + "px";
  el.style.height = rect.height + "px";
  document.body.append(el);
  el.focus({ preventScroll: true });
  el.select();
  let done = false;
  const finish = (save) => {
    if (done) return;
    done = true;
    const s = el.value.trim();
    el.remove();
    if (!save) return;
    if (
      !(k === "multiplier" || k.startsWith("at") ? /^\d+(?:\.\d+)?$/ : /^-?\d+$/).test(s) ||
      +s < +x.dataset.min ||
      +s > +x.dataset.max
    ) {
      notify("可输入 " + x.dataset.min + " ～ " + x.dataset.max + "，已保留原值");
      return;
    }
    numberSet(k, +s);
  };
  el.onblur = () => finish(true);
  el.onkeydown = (ev) => {
    ev.stopPropagation();
    if (ev.key === "Escape" || ev.key === "Enter") {
      ev.preventDefault();
      finish(ev.key === "Enter");
      numEl(k)?.focus({ preventScroll: true });
    }
    if (ev.key === "ArrowUp" || ev.key === "ArrowDown") {
      ev.preventDefault();
      el.value = clamp(+el.value + (ev.key === "ArrowUp" ? 1 : -1), +x.dataset.min, +x.dataset.max);
    }
  };
}
