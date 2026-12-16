let dock = "",
  opened = [],
  docIndex = 0;
const here = () => entryAddress(sel.a, sel.k, sel.d, sel.e);
const allPages = () => [
  ...packPages(pack()).map((s,k)=>[s,-1,k]),
  ...pack().actors.flatMap((a, i) => a.pages.map((s, j) => [s, i, j])),
];
const allRows = () =>
  allPages().flatMap(([s, a, k]) =>
    [s, ...s.dice].flatMap((d, j) =>
      d.entries.map((e, n) => ({
        e,
        s,
        a,
        k,
        d: j - 1,
        id: entryAddress(a, k, j - 1, n),
        path: (a < 0 ? (k ? "状态" : "阵营") : pack().actors[a].name) + " / " + s.name + (j ? " / 第 " + j + " 骰" : ""),
      })),
    ),
  );
function positions() {
  return { pack: pack(), page: skillNow(), d: sel.d, e: sel.e, scroll: 0 };
}
function documents() {
  const list = allPages();
  opened = opened.filter((o) => o.pack === pack() && list.some(([s]) => s === o.page));
  let active = opened.findIndex((o) => o.page === skillNow());
  if (active < 0) {
    if (opened.length > 11) opened.shift();
    opened.push(positions());
    active = opened.length - 1;
  }
  docIndex = active;
  Object.assign(opened[active], { d: sel.d, e: sel.e });
  return (
    '<div class="documents" role="tablist" aria-label="打开的技能和被动">' +
    opened
      .map(
        (o, j) =>
          '<div class="pageTab' +
          (j === active ? " selected" : "") +
          '">' +
          btn(
            "tab:" + j,
            esc(o.page.name),
            "",
            "切换到 " + o.page.name,
            'role="tab" aria-selected="' + (j === active) + '"',
          ) +
          (opened.length > 1 ? tool("untab:" + j, "close", "关闭标签 · 保留草稿", "mini") : "") +
          "</div>",
      )
      .join("") +
    '<div class="grow"></div>' +
    btn("find", "查找" + ic("search"), "flat minor quiet", "全包查找 · Ctrl P") +
    "</div>"
  );
}
function switchDoc(i, close = false) {
  const target = opened[i];
  if (!target) return;
  if (close) {
    opened.splice(i, 1);
    if (i !== docIndex) {
      docIndex = opened.findIndex((o) => o.page === skillNow());
      redrawTabs();
      return;
    }
    i = clamp(i, 0, opened.length - 1);
  }
  const next = opened[i];
  if (!next) return;
  const row = allPages().find((t) => t[0] === next.page);
  if (row) {
    go(row[1], row[2], next.d, next.e);
    if (close) {
      opened = opened.filter((o) => o !== target);
      redrawTabs();
    }
  }
}
function redrawTabs() {
  let tabs = q(".documents");
  if (!tabs) return;
  tabs.outerHTML = documents();
  icons(q(".documents"));
  showSelectedTab();
}
function showSelectedTab() {
  const x = q(".documents .selected"),
    list = q(".documents");
  if (!x) return;
  const r = x.getBoundingClientRect(),
    s = list.getBoundingClientRect();
  if (r.right > s.right - 80) list.scrollLeft += r.right - s.right + 80;
  if (r.left < s.left) list.scrollLeft -= s.left - r.left;
}
