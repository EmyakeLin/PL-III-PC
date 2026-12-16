let editAddr = "main",
  adding = false;
function pickTime(el, addr = "main", create = false) {
  editAddr = addr;
  adding = create;
  menu(
    el,
    Object.entries(T)
      .map(([id, t]) => opt("time:" + id, t, id, "", !create && getE(addr)?.trigger === id))
      .join(""),
    true,
    true,
  );
}
function newRule(t) {
  let e = entry("", t);
  place().entries.push(e);
  sel.e = place().entries.length - 1;
  testing = false;
}
function timeSet(t) {
  if (editAddr === "main") {
    startRule(t);
    return;
  }
  let [a, k, d, e] = pos(editAddr);
  Object.assign(sel, { a, k, d, e });
  remember();
  getE(editAddr).trigger = t;
  markDie(place());
  render(true);
  actBtn("trigger:" + editAddr)?.focus({ preventScroll: true });
}
const menuLabel = (t) => '<div class="menuHead">' + esc(t) + "</div>";
const flip = (by) => variantGo("ABC"[("ABC".indexOf(variant) + by + 3) % 3]);
function removeItem(arr, i, what, cb) {
  confirmDo(
    "移除" + what,
    "从本地草稿移除，之后可撤销。",
    () =>
      change(() => {
        arr.splice(i, 1);
        cb();
      }, true),
    "移除",
  );
}
