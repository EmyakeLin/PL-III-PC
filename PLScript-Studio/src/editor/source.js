function fitCode(x) {
  const box = x.parentElement,
    pre = x.previousElementSibling;
  compactPaint(x);
  const h = 320;
  const prevTop = x.scrollTop,
    prevLeft = x.scrollLeft;
  x.style.height = "28px";
  let height = wrapSource ? Math.max(28, Math.min(h, x.scrollHeight + 1)) : 36;
  x.style.height = height + "px";
  x.scrollLeft = prevLeft;
  x.scrollTop = prevTop;
  pre.style.height = x.clientHeight + "px";
  pre.style.width = x.clientWidth + "px";
  sync(x);
}
function toggleWrap(mode = !wrapSource) {
  const mem = editorLocation();
  wrapSource = mode;
  for (const x of qa("[data-code]")) {
    x.wrap = mode ? "soft" : "off";
    const b = x.parentElement;
    b.classList.toggle("wrap", mode);
    b.classList.toggle("nowrap", !mode);
    fitCode(x);
  }
  for (const b of qa('[data-do="wrap"]')) {
    b.textContent = mode ? "自动折行" : "横向滚动";
    b.setAttribute("aria-pressed", mode);
  }
  restoreEditor(mem);
}
const codeInput = () => (variant === "C" ? q('[data-code="main"]') : q('[data-code="' + here() + '"]'));
function plainLine(s) {
  return s.replace(/[\r\n\u2028\u2029]+[ \t]*/g, " ").replace(/\t/g, " ");
}
function codeChange(x, withHints = false) {
  const adr = x.dataset.code;
  let e = getE(adr);
  const value = plainLine(x.value);
  if (value !== x.value) {
    const pos = plainLine(x.value.slice(0, x.selectionStart)).length;
    x.value = value;
    x.setSelectionRange(pos, pos);
  }
  if (value !== e.line) {
    remember("code" + adr);
    setLine(e, value);
  }
  x.previousElementSibling.innerHTML = high(x.value);
  fitCode(x);
  if (adr === "main" || variant === "A" || variant === "B") {
    showIssue(x);
    refreshTrial();
    renderPipe();
  }
  if (withHints) complete(x);
  else hideHints();
}
function writeCode(x, s, l = x.selectionStart, r = x.selectionEnd) {
  if (x.value.length + s.length - (r - l) > ScriptLimits.length) {
    notify("脚本超过 " + ScriptLimits.length + " 个字符，未插入");
    return;
  }
  x.setRangeText(s, l, r, "end");
  x.focus({ preventScroll: true });
  codeChange(x);
  revealCursor(x);
}
function revealCursor(x) {
  const mirror = x.previousElementSibling;
  const start = x.selectionStart,
    end = x.selectionEnd,
    prefix = x.value.slice(0, start);
  mirror.textContent = "";
  const locator = document.createElement("span");
  locator.textContent = x.value.slice(start, end) || "\u200b";
  mirror.append(document.createTextNode(prefix), locator, document.createTextNode(x.value.slice(end)));
  const rect = locator.getClientRects()[0],
    base = mirror.getBoundingClientRect();
  if (rect) {
    const l = rect.left - base.left + mirror.scrollLeft,
      t = rect.top - base.top + mirror.scrollTop;
    if (l < x.scrollLeft || l + rect.width > x.clientWidth + x.scrollLeft - 8)
      x.scrollLeft = Math.max(0, l - Math.min(40, x.clientWidth * 0.15));
    if (t < x.scrollTop || t + rect.height > x.scrollTop + x.clientHeight)
      x.scrollTop = Math.max(0, t - 12);
  }
  mirror.innerHTML = high(x.value);
  sync(x);
}
function insertCommand(s) {
  const x = codeInput();
  if (!x) {
    editLine(s, true);
    return;
  }
  let l = x.selectionStart,
    r = x.selectionEnd;
  if (!x.dataset.touched) l = r = x.value.length;
  if (l === r && l > 0 && l < x.value.length && !/\|\s*$/.test(x.value.slice(0, l))) {
    const more = x.value.slice(l).search(/(?<!\|)\|(?!\|)/);
    r = l = more < 0 ? x.value.length : l + more;
  }
  const a = x.value.slice(0, l).trimEnd(),
    b = x.value.slice(r).trimStart(),
    left = a ? (a.endsWith("|") ? " " : " | ") : "",
    right = b ? (b.startsWith("|") ? " " : " | ") : "";
  writeCode(x, left + s + right, a.length, x.value.length - b.length);
}
function renderPipe() {
  if (variant === "C") {
    bindInline();
    return;
  }
  const panel = $("pipeView");
  if (!panel) return;
  const text = current()?.line || "",
    parts = segments(text);
  let idx = 0;
  panel.innerHTML =
    (!pipeVisible
      ? ""
      : '<div class="pipes">' +
        parts
          .map((str, i) => {
            let content = "",
              last = 0;
            for (let m of str.matchAll(/(?<![\w.-])\d+(?![\w.])/g)) {
              content +=
                esc(str.slice(last, m.index)) +
                number("literal" + idx++, Number(m[0]), 0, 99999, "第 " + (i + 1) + " 节数值");
              last = m.index + m[0].length;
            }
            return (
              '<div class="pipePiece" data-do="locate:' +
              i +
              '" tabindex="0" role="button"><small>' +
              (i + 1) +
              "</small><code>" +
              content +
              esc(str.slice(last)) +
              "</code></div>"
            );
          })
          .join("") +
        "</div>") +
    (parts.length > ScriptLimits.steps
      ? '<p class="warn">超过 ' + ScriptLimits.steps + " 节，需拆分脚本。</p>"
      : "");
}
function changeConstant(i, value) {
  let pos = 0,
    e = current(),
    x = codeInput();
  setLine(
    e,
    e.line.replace(/(?<![\w.-])\d+(?![\w.])/g, (n) => (pos++ === i ? value : n)),
  );
  x.value = e.line;
  codeChange(x);
}
