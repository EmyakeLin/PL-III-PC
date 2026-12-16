let stamp,
  restoreFocus,
  popAnchor = null;
const textBlock = (s) => '<pre class="popupCode">' + esc(s) + "</pre>",
  note = (s) => '<p class="info">' + esc(s) + "</p>";
function notify(t) {
  clearTimeout(stamp);
  $("toast").textContent = t;
  $("toast").hidden = false;
  stamp = setTimeout(() => ($("toast").hidden = true), 2900);
}

function toggleRail(open) {
  $("rail").classList.toggle("reveal", open);
  $("veil").hidden = !open;
  actBtn("sidebar")?.setAttribute("aria-expanded", String(open));
  $("main").inert = open;
  $("switch").inert = open;
  if (open) q(".pick", $("rail"))?.focus({ preventScroll: true });
}
function clearPop() {
  if (popAnchor) popAnchor.setAttribute("aria-expanded", "false");
  $("pop").hidden = true;
  $("pop").innerHTML = "";
  $("tip").hidden = true;
  popAnchor = null;
}
function closeAll() {
  roleSession = null;
  clearPop();
  hideHints();
  $("overlay").hidden = true;
  $("overlay").innerHTML = "";
  $("page").inert = false;
  toggleRail(false);
  if (restoreFocus?.isConnected) restoreFocus.focus({ preventScroll: true });
  restoreFocus = null;
  histButtons();
}
function menu(el, body, wide = false, search = false) {
  hideHints();
  const anchor = el?.isConnected ? el : q("#bar"),
    r = anchor.getBoundingClientRect(),
    p = $("pop");
  clearPop();
  popAnchor = anchor;
  anchor.setAttribute("aria-expanded", "true");
  p.className = wide ? "wide" : "";
  p.innerHTML =
    (search
      ? '<input autocomplete="off" class="field" id="filterPop" aria-label="搜索" placeholder="输入名称筛选">'
      : "") +
    '<div class="menuBody">' +
    body +
    '<div class="menuEmpty" hidden>没有匹配项</div></div>';
  p.hidden = false;
  p.style.maxHeight = "";
  p.style.height = "";
  const below = innerHeight - r.bottom - 15,
    above = r.top - 15;
  let top = below < p.offsetHeight && above > below;
  p.style.maxHeight = Math.min(450, innerHeight - 16, Math.max(144, top ? above : below)) + "px";
  if (search) p.style.height = p.offsetHeight + "px";
  p.style.left = clamp(r.left, 8, innerWidth - p.offsetWidth - 8) + "px";
  p.style.top =
    clamp(top ? r.top - 6 - p.offsetHeight : r.bottom + 6, 8, innerHeight - p.offsetHeight - 8) + "px";
  p.style.transformOrigin = top ? "bottom" : "top";
  icons(p);
  qa("button", p).forEach((b) => b.setAttribute("role", "menuitem"));
  const x = q("input", p) || q(".pick", p) || q("button", p);
  x?.focus({ preventScroll: true });
  if (!search && x) x.scrollIntoView({ block: "nearest" });
}
function saveDraft(downloadOnly = false) {
  if (cloud && downloadOnly !== true) return cloud.save();
  const p = cloud ? cloud.backup() : pack();
  download(p.name + ".plscript.json", JSON.stringify({ format: "PLScript-Studio/1", pack: p }, null, 2));
  if (!cloud) dirty = false;
  histButtons();
  closeAll();
  notify("已导出当前卡包草稿");
}
function dismissSheet() {
  const form = q("#overlay form");
  if (!form) return;
  if (form.dataset.changed && q("button[type=submit]", form)) {
    if (!q("#discard", form)) {
      q(".confirm", form).insertAdjacentHTML(
        "afterbegin",
        '<div id="discard" class="cluster"><span class="quiet">还有未保存的内容</span>' +
          btn("discard", "放弃改动", "flat danger") +
          btn("resume", "继续编辑", "flat") +
          "</div>",
      );
      q('[data-do="resume"]', form).focus();
    } else q("#discard", form).remove();
    return;
  }
  closeAll();
}
function sheet(title, body, fn, save = "确定", cls = "") {
  hideHints();
  const anchor = popAnchor;
  clearPop();
  const o = $("overlay");
  if (o.hidden) restoreFocus = anchor || document.activeElement;
  $("page").inert = true;
  $("switch").inert = true;
  o.innerHTML =
    '<form class="sheet ' +
    cls +
    '" role="dialog" aria-modal="true" aria-labelledby="modalTitle"><div class="spread"><h2 id="modalTitle">' +
    esc(title) +
    "</h2>" +
    tool("close", "close", "关闭") +
    '</div><div class="body">' +
    body +
    "</div>" +
    (fn
      ? '<div class="row confirm"><span id="formError" class="warn minor" role="alert"></span>' +
        btn("close", "取消", "flat") +
        '<button class="primary" type="submit">' +
        esc(save) +
        "</button></div>"
      : "") +
    "</form>";
  o.hidden = false;
  icons(o);
  q("form", o).oninput = (ev) => {
    ev.currentTarget.dataset.changed = "1";
    q("#discard", ev.currentTarget)?.remove();
  };
  q("form", o).onsubmit = (ev) => {
    ev.preventDefault();
    if (!fn) return;
    try {
      const obj = Object.fromEntries(new FormData(ev.currentTarget));
      if (fn(obj) !== false) closeAll();
    } catch (err) {
      $("formError").textContent = err.message;
    }
  };
  const x = q("input,textarea", o) || q("button", o);
  x?.focus({ preventScroll: true });
  x?.select?.();
}
const confirmDo = (title, detail, fn, label = "确定") =>
  sheet(
    title,
    note(detail),
    () => {
      fn();
    },
    label,
  );
function copyText(s) {
  const fallback = () => {
    let input = document.createElement("textarea");
    input.style.position = "fixed";
    input.style.left = "-3000px";
    input.value = s;
    document.body.append(input);
    input.select();
    let ok = document.execCommand("copy");
    input.remove();
    notify(ok ? "已复制" : "浏览器未允许复制，请选中脚本复制");
  };
  if (navigator.clipboard?.writeText)
    navigator.clipboard
      .writeText(s)
      .then(() => notify("已复制"))
      .catch(fallback);
  else fallback();
}
