function closeRowView() {
  return viewport.preserve(() => closeRowViewContent());
}
function closeRowViewContent() {
  const area = $("inlineArea");
  if (!area || variant === "C") return;
  const body = area.closest(".docLineBody");
  currentEditor?.stop();
  area.remove();
  if (body) {
    const src = q(".source", body);
    if (src) {
      src.hidden = false;
      const x = q("textarea", src);
      x.value = getE(x.dataset.code).line;
      fitCode(x);
      showIssue(x);
    }
  }
}
function showRowView(addr) {
  return viewport.preserve(() => showRowViewContent(addr));
}
function showRowViewContent(addr) {
  const row = q('[data-loc="' + addr + '"]');
  if (!row) return;
  const already = q("#inlineArea", row);
  closeRowViewContent();
  if (already) return;
  const src = q(".source", row);
  if (!src) return;
  src.hidden = true;
  src.insertAdjacentHTML("afterend", '<div id="inlineArea"></div>');
  bindInline();
  queueSliders();
}
function refreshCompact(item) {
  const x = q('[data-code="' + item.id + '"]');
  if (!x) return;
  x.value = item.line;
  const row = x.closest(".docLine");
  if (row) {
    const desc = q("[data-desc]", row);
    if (desc) {
      desc.value = item.desc;
      fitText(desc);
    }
    const trigger = q(".timeLink", row);
    if (trigger) trigger.textContent = T[item.trigger] || item.trigger;
  }
  showIssue(x);
  queueSliders();
}
function textNode(name, text = "", cls = "") {
  const el = document.createElement(name);
  el.textContent = text;
  el.className = cls;
  return el;
}

function compactPaint(x) {
  const node = textNode,
    meta = cloud ? cloud.info : compactMeta;
  function highlight(text, where, marked = -1) {
    drawScript(text, where, marked, meta, node);
  }

  const n = x.selectionStart || 0,
    index =
      document.activeElement === x ? (x.value.slice(0, n).match(/(?<!\|)\|(?!\|)/g) || []).length : -1;
  const pre = x.previousElementSibling;
  if (pre && pre.tagName === "PRE") {
    highlight(x.value, pre, index);
    sync(x);
  }
}
const compactMeta = cloud ? null : localInfo();
document.addEventListener("selectionchange", () => {
  const x = document.activeElement;
  if (x?.dataset?.code) compactPaint(x);
});
document.addEventListener("focusin", (ev) => {
  if (ev.target.dataset.code) compactPaint(ev.target);
});
document.addEventListener("focusout", (ev) => {
  if (ev.target.dataset.code) compactPaint(ev.target);
});
