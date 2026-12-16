const batchChoice = new Set();
function chosenRows() {
  return allRows().filter((r) => batchChoice.has(r.e) && (!r.e.native||r.e.stack));
}
function batchBar() {
  const n = chosenRows().length;
  return (
    '<strong>批量编辑</strong><span class="quiet" aria-live="polite">已选 ' +
    n +
    ' 条</span><span class="grow"></span>' +
    btn("batchAll", n ? "清空选择" : "全选脚本", "flat minor") +
    btn("batchTime", "统一时机", "outline minor", "", n ? "" : "disabled") +
    btn("batchWho", "统一主体", "outline minor", "", n ? "" : "disabled") +
    btn("batchTail", ic("plus") + "追加步骤", "primary minor", "仅用于 PLScript", n && !chosenRows().some(r=>r.e.stack) ? "" : "disabled")
  );
}
function syncBatchChoice() {
  if (!$("bulkTools")) return;
  for (const b of qa("[data-mark]")) {
    const selected = batchChoice.has(getE(b.dataset.mark));
    b.setAttribute("aria-pressed", selected);
    b.classList.toggle("checked", selected);
  }
  $("bulkTools").innerHTML = batchBar();
  icons($("bulkTools"));
}
function massUpdate(key, value) {
  const rows = chosenRows();
  if (!rows.length) return;
  if(key==="line"&&rows.some(r=>r.e.stack))throw Error("原生栈不能追加 PLScript 管道。");
  const next = rows.map(({ e }) =>
    key === "line" ? [e.line.replace(/\s*\|?\s*$/, ""), value].filter(Boolean).join(" | ") : value,
  );
  if (
    key === "line" &&
    next.some((x) => x.length > ScriptLimits.length || segments(x).length > ScriptLimits.steps)
  )
    throw Error("有词条会超过长度或管道上限，未修改。");
  change(
    () =>
      rows.forEach(({ e, d, s }, i) => {
        e[key] = next[i];
        if (d >= 0) markDie(s.dice[d]);
      }),
    true,
  );
}
function batchSkill(s, a, k) {
  const old = sel,
    picked = old.a === a && old.k === k;
  sel = { ...old, a, k, d: picked ? old.d : -2, e: picked ? old.e : -1 };
  try {
    const nr = { n: 0 },
      prefix = a + ":" + k;
    return (
      '<article class="batchSkill mx' +
      (picked ? " active" : "") +
      '" data-project="' +
      prefix +
      '"><div class="batchHeading"><span class="quiet">' +
      esc(scopeTitle()) +
      "</span>" +
      (effectPage() ? effectHeading(s) : titleBtn("skill", s.name, "batchName")) +
      (s.passive
        ? ""
        : '<span class="quiet">费用</span>' +
          nudge("cost", s.cost, 0, 30, "费用") +
          btn("range", ranges[s.range] + ic("down"), "flat minor") +
          btn("newDie", ic("plus") + "骰子", "flat minor")) +
      "</div>" +
      [s, ...s.dice].map((x, j) => docBlock(x, j - 1, nr)).join("") +
      "</article>"
    );
  } finally {
    sel = old;
  }
}
function variantB() {
  return (
    '<div class="bulkWork"><div id="bulkTools">' +
    batchBar() +
    '</div><section class="matrix batchMatrix">' +
    allPages()
      .map(([s, a, k]) => batchSkill(s, a, k))
      .join("") +
    "</section></div>"
  );
}
function currentBatch() {
  if (variant !== "B") return;
  const addr = sel.a + ":" + sel.k;
  const row = q('[data-project="' + addr + '"]');
  if (!row) return;
  const pane = q(".batchMatrix");
  pane.scrollTop += row.getBoundingClientRect().top - pane.getBoundingClientRect().top - 6;
}
function selectForBatch(el) {
  if (variant !== "B" || !el?.closest) return;
  const group = el.closest("[data-project]");
  if (!group) return;
  const [a, k] = pos(group.dataset.project);
  if (sel.a !== a || sel.k !== k) {
    Object.assign(sel, { a, k, d: -1, e: 0 });
    revisions.breakGroup();
    for (const row of qa(".batchSkill.active")) row.classList.remove("active");
    group.classList.add("active");
    nav();
    icons($("rail"));
    queueSliders();
  }
}
function editBatchDie() {
  return viewport.preserve(() => editBatchDieContent());
}
function editBatchDieContent() {
  if (sel.d < 0) return;
  const row = q(".docBlock.isBlock");
  if (!row) return;
  const previous = $("batchDice");
  if (previous) {
    const same = row.contains(previous);
    previous.remove();
    if (same) return;
  }
  q(".faceLine", row).insertAdjacentHTML("afterend", '<div id="batchDice">' + diceConfig() + "</div>");
  icons($("batchDice"));
  syncControls();
  queueSliders();
}
