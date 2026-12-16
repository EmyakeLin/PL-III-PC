function dieScore(d) {
  let b = d.base_value ?? 0,
    m = d.multiplier ?? 1,
    f = d.final_bonus ?? 0,
    x = d.roll_max ?? sides[d.level - 1];
  return (
    (m !== 1 && b ? "(" : "") +
    (b ? b + "+" : "") +
    "1~" +
    x +
    (m !== 1 && b ? ")" : "") +
    (m !== 1 ? " × " + m : "") +
    (f ? " " + (f > 0 ? "+" : "−") + Math.abs(f) : "")
  );
}
function damageText(d) {
  return (d.parts || []).map((p) => (p.aoe ? "群体 " : "") + p.n + " " + p.kind).join(" + ");
}
function dieName(d) {
  return (
    esc(types[d.type]) +
    ' <b class="diceValue">' +
    esc(dieScore(d)) +
    "</b>" +
    (d.parts?.length ? '<span class="hitLabel">' + esc(damageText(d)) + "</span>" : "")
  );
}
function dieTabs() {
  const s = skillNow();
  return (
    '<div class="slots">' +
    btn(
      "die:-1",
      "技能本体" + (s.entries.length ? "<small>" + s.entries.length + "</small>" : ""),
      "die" + (sel.d === -1 ? " focus" : ""),
      "",
      'aria-pressed="' + (sel.d === -1) + '"',
    ) +
    s.dice
      .map((d, i) =>
        btn(
          "die:" + i,
          "<small>" + (i + 1) + "</small>" + dieName(d),
          "die face-" + d.type + (sel.d === i ? " focus" : ""),
          "第 " + (i + 1) + " 骰 · " + types[d.type] + " " + dieScore(d) + " " + damageText(d),
          'draggable="true" data-drop="die' + i + '" aria-pressed="' + (sel.d === i) + '"',
        ),
      )
      .join("") +
    btn("newDie", ic("plus"), "die plus", "添加骰子") +
    "</div>"
  );
}
function damageRows(d) {
  if (!attack(d) && !d.parts.length) return "";
  const list = d.parts.length ? d.parts : [{ n: 0, kind: null }];
  return (
    list
      .map(
        (part, i) =>
          '<div class="chooseRow hitRow"><span>' +
          (i ? "伤害 " + (i + 1) : "伤害部分") +
          '</span><div class="pickList">' +
          nudge("part" + i, part.n, 0, 99999, "伤害值") +
          (grades.slice(0, 3).includes(part.kind) || !part.kind ? grades.slice(0, 3) : [part.kind])
            .map((kind) => choice("grade:" + i + ":" + kind, kind, kind === part.kind))
            .join("") +
          (grades.slice(0, 3).includes(part.kind) ? choice("areaPart:" + i, "群伤", !!part.aoe) : "") +
          (part.kind && d.entries.length + d.parts.length > 1 ? btn("partOrder:" + i, "顺序 " + (part.at + i + 1), "flat quiet", "调整这段伤害与词条的结算顺序") : "") +
          (part.kind ? tool("removePart:" + i, "minus", "移除这段伤害", "mini") : "") +
          (part.kind && i === list.length - 1 ? tool("newPart", "plus", "再加一段伤害", "mini") : "") +
          "</div></div>",
      )
      .join("") +
    (cloud && attack(d) && d.parts.length ? btn("trialHit","命中试算","flat quiet") : "") +
    (!attack(d) && d.parts.length
      ? note("防御骰不产生普通命中。已保留切换前的伤害，改回进攻骰可继续编辑。")
      : "")
  );
}
function pointControls(d) {
  const x = d.roll_max ?? sides[d.level - 1],
    alt = d.calc_formula && d.calc_formula !== "+";
  return (
    '<div class="formulaRow">' +
    [
      ["base_value", "基础点数 B", d.base_value ?? 0, -999],
      ["ceiling", "变动上限 X", x, 1],
      ["multiplier", "倍率 M", d.multiplier ?? 1, 0],
      ["final_bonus", "最终加成 R", d.final_bonus ?? 0, -999],
    ]
      .map(([k, t, v, min]) => "<label>" + t + number(k, v, min, 9999, t) + "</label>")
      .join("") +
    (d.roll_max != null ? btn("resetMax", "跟随骰级", "flat quiet") : "") +
    "</div>" +
    note(alt ? "这枚骰子使用原有自定义算式。" : "最终点数 = (B + 变动点数) × M + R")
  );
}
function diceConfig() {
  if (sel.d < 0) return "";
  let d = place();
  const opts = Object.entries(types).filter(([k]) => !["blank", "skip"].includes(k) || d.type === k);
  return (
    '<div class="dicePanel"><div class="chooseRow"><span>骰型</span><div class="pickList">' +
    opts.map(([k, v]) => choice("type:" + k, v, k === d.type)).join("") +
    '</div><div class="diceTools">' +
    tool("dieLeft", "left", "前移一位", "mini") +
    tool("dieRight", "right", "后移一位", "mini") +
    tool("cloneDie", "copy", "复制此骰", "mini") +
    tool("removeDie", "trash", "移除此骰", "mini") +
    '</div></div><div class="chooseRow"><span>骰级</span><div class="pickList">' +
    sides
      .map((s, i) => choice("level:" + (i + 1), "d" + s, d.level === i + 1, i + 1 + " 级 · 1~" + s))
      .join("") +
    btn(
      "points",
      "点数" + ic("down"),
      "flat quiet inspect" + (showPoints ? " expanded" : ""),
      "编辑基础点数、变动点数上限、倍率与最终加成",
      'aria-expanded="' + showPoints + '"',
    ) +
    "</div></div>" +
    (showPoints ? pointControls(d) : "") +
    damageRows(d) +
    (d.printed_text != null || d.printPrevious != null
      ? '<div class="printEdit">' +
        btn("printEdit", d.printPrevious != null ? "核对原文" : "卡面原文", "quietLink") +
        "<span>" +
        esc(d.printed_text ?? d.printPrevious) +
        "</span></div>"
      : "") +
    "</div>"
  );
}
function slots() {
  if (!active()) return "";
  return (
    '<div class="skillBase"><div class="chooseRow"><span>射程</span><div class="pickList">' +
    ranges.map((r, i) => choice("setRange:" + i, r, skillNow().range === i)).join("") +
    '</div></div><div id="diceZone">' +
    dieTabs() +
    diceConfig() +
    "</div></div>"
  );
}
