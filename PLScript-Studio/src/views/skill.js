function documentRow(e, addr, index) {
  const raw = typeof e.raw === "string";
  const focus = addr === here() ? " current" : "";
  return (
    '<div class="docLine' +
    focus +
    '" data-loc="' +
    addr +
    '">' +
    (variant === "B" && (!e.native||e.stack)
      ? btn(
          "markEntry:" + addr,
          ic("tick"),
          "markEntry" + (batchChoice.has(e) ? " checked" : ""),
          "选择词条",
          'data-mark="' + addr + '" aria-pressed="' + batchChoice.has(e) + '"',
        )
      : '<span class="ln">' + String(index).padStart(2, "0") + "</span>") +
    '<div class="docLineBody"><div class="stmt">' +
    (raw
      ? '<span class="caption">原生简写</span>'
      : btn(
          "trigger:" + addr,
          esc(T[e.trigger] || e.trigger),
          "timeLink",
          "更改触发时机 · " + T[e.trigger],
        ) +
        btn("rowSubject:" + addr, esc(subjects[e.subject]), "condLink", "更改词条主体") +
        (e.raw?.when ? btn("gate", "条件", "condLink", "查看该词条的附加条件") : "") +
        ((e.damage_part ?? e.raw?.operation?.damage_part)
          ? '<span class="condLink">伤害部分</span>'
          : e.raw?.damage_part ? '<span class="condLink">伤害展示</span>' : "") +
        '<textarea data-desc="' +
        addr +
        '" class="wording" rows="1" maxlength="' +
        (cloud ? 400 : ScriptLimits.description) +
        '" placeholder="写说明…" aria-label="词条说明">' +
        esc(e.desc) +
        "</textarea>") +
    '<div class="stmtTools">' +
    entryMode(e,addr) +
    (e.stack ? "" : e.native
      ? btn("convert", "改写", "quietLink")
      : btn("showPipes:" + addr, "管道", "quietLink", "在此行展开脚本、管道与试算") +
        tool("copy", "copy", "复制脚本", "mini")) +
    tool("entryMenu", "more", "词条操作", "mini") +
    "</div></div>" +
    (e.stack ? stackPanel(e,addr) : e.native
      ? btn("native:" + addr, ic("code") + esc(raw ? e.raw : "原生操作") + ic("right"), "rawSource")
      : source(e, addr)) +
    '<div class="inlineIssue" aria-live="polite"></div></div></div>'
  );
}
function docBlock(slot, d, serial) {
  const selected = sel.d === d,
    die = d >= 0,
    attr = ' data-block="' + d + '"';
  let controls = die
    ? '<div class="faceLine">' +
      btn(
        "focusDie:" + d,
        "<b>" +
          String(d + 1).padStart(2, "0") +
          "</b> " +
          esc(types[slot.type]) +
          " <b>" +
          esc(dieScore(slot)) +
          "</b>",
        "faceName",
        "编辑第 " + (d + 1) + " 骰",
        'draggable="true" data-drop="die' + d + '"',
      ) +
      '<div class="partText">' +
      (slot.parts || [])
        .map(
          (part, j) =>
            '<span class="partEdit">' +
            number("part" + j, part.n, 0, 99999, "第 " + (d + 1) + " 骰伤害") +
            btn("partEdit:" + j, esc((part.aoe ? "群体 " : "") + part.kind), "", "编辑伤害等级") +
            "</span>",
        )
        .join("") +
      (!slot.parts.length && attack(slot) ? btn("newPart", ic("plus") + "伤害", "quietLink") : "") +
      "</div>" +
      '<span class="grow"></span>' +
      btn("config", ic("pen") + "骰面", "quietLink") +
      btn("blockAdd:" + d, ic("plus") + "词条", "quietLink") +
      "</div>"
    : '<div class="faceLine"><b>' +
      esc(active() ? "技能本体" : faction() ? scopeTitle() : "角色被动") +
      '</b><span class="grow"></span>' +
      btn("blockAdd:-1", ic("plus") + "词条", "quietLink") +
      "</div>";
  return (
    '<section class="docBlock face-' +
    (die ? slot.type : "base") +
    (selected ? " isBlock" : "") +
    '"' +
    attr +
    ">" +
    controls +
    slot.entries.map((e, j) => documentRow(e, entryAddress(sel.a, sel.k, d, j), ++serial.n)).join("") +
    (!slot.entries.length
      ? '<div class="beginLine">' +
        (slot.description ? "<p>" + esc(slot.description) + "</p>" : "") +
        btn("blockAdd:" + d, "写入 PLScript…", "draftLine") +
        "</div>"
      : "") +
    "</section>"
  );
}
function ide() {
  const s = skillNow(),
    serial = { n: 0 };
  return (
    '<div class="ide">' +
    documents() +
    '<div class="ideTools">' +
    btn("wrap", wrapSource ? "自动折行" : "横向滚动", "flat minor", "切换脚本显示方式") +
    btn("pipeline", "管道", "flat minor") +
    btn("problems", "检查", "flat minor", "检查全包脚本结构") +
    btn("pipe", ic("plus") + "命令", "flat minor", "插入到当前脚本") +
    btn("exampleMenu", "配方", "flat minor") +
    '<span class="grow"></span>' +
    btn("config", "配置", "flat minor", "当前词条与骰面") +
    btn("trial", ic("play") + "试算", "flat minor onPaper", "Ctrl Enter") +
    "</div>" +
    '<div class="desk codeDesk"><article class="work"><div class="readContext">' +
    esc(pack().name) +
    "　/　" +
    esc(scopeTitle()) +
    '</div><div class="fileTitle">' + (effectPage() ? effectHeading(s) : '<input data-skillname value="' +
    esc(s.name) +
    '" maxlength="64" aria-label="名称" autocomplete="off">') +
    (s.draft
      ? '<span class="origin">试写</span>'
      : s.out_of_combat
        ? '<span class="origin">战斗外</span>'
        : "") +
    (active()
      ? '<div class="row"><span class="quiet">费用</span>' +
        nudge("cost", s.cost, 0, 30, "费用") +
        '</div><div class="pickList">' +
        ranges.map((r, i) => choice("setRange:" + i, r, s.range === i)).join("") +
        "</div>"
      : "") +
    (!faction() ? tool("skillMenu", "more", "更多操作", "mini") : "") +
    "</div>" +
    [s, ...s.dice].map((x, j) => docBlock(x, j - 1, serial)).join("") +
    (active() ? btn("newDie", ic("plus") + "添加骰子", "flat addDie") : "") +
    "</article></div>" +
    '<div id="dock" hidden></div><div class="statusLine"><span id="loc"></span><span class="grow"></span><span id="cursor"></span></div></div>'
  );
}
function rememberPos() {
  const state = opened[docIndex];
  if (state && state.page === skillNow() && q(".codeDesk")) {
    state.d = sel.d;
    state.e = sel.e;
    state.scroll = q(".codeDesk").scrollTop;
  }
}
function setActiveAt(el) {
  if (variant === "C" || !el?.closest || el.closest("#plsHelper")) return;
  selectForBatch(el);
  const block = el.closest("[data-block]");
  if (!block) return;
  const line = el.closest("[data-loc]"),
    d = +block.dataset.block;
  const i = line ? pos(line.dataset.loc)[3] : d === sel.d ? sel.e : 0;
  if (
    d === sel.d &&
    i === sel.e &&
    block.classList.contains("isBlock") &&
    (!line || line.classList.contains("current"))
  )
    return;
  return viewport.preserve(() => {
    if (variant === "B" && $("batchDice") && !block.contains($("batchDice"))) $("batchDice").remove();
    sel.d = d;
    sel.e = i;
    revisions.breakGroup();
    showSubject = false;
    for (const item of qa(".docBlock")) item.classList.toggle("isBlock", item === block);
    for (const item of qa(".docLine")) item.classList.toggle("current", item.dataset.loc === here());
    rememberPos();
    helperSync();
    updateDock();
    cursorStatus();
  }, el);
}
function cursorStatus() {
  if (!$("loc")) return;
  const x = codeInput(),
    e = current(),
    d = place();
  $("loc").textContent =
    (sel.d < 0
      ? active()
        ? "技能本体"
        : faction()
          ? scopeTitle()
          : "角色被动"
      : "第 " + (sel.d + 1) + " 骰 · " + types[d.type]) + (e ? "  /  " + T[e.trigger] : "");
  $("cursor").textContent = x
    ? "第 " +
      (1 + (x.value.slice(0, x.selectionStart).match(/(?<!\|)\|(?!\|)/g) || []).length) +
      " 节  ·  " +
      x.value.length +
      " 字符"
    : e?.native
      ? "原生词条"
      : "";
}
