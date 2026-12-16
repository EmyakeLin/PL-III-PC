function ruleTabs() {
  const items = place().entries;
  return (
    '<div class="rules">' +
    (active()
      ? '<span class="quiet">' + (sel.d < 0 ? "技能词条" : "第 " + (sel.d + 1) + " 骰词条") + "</span>"
      : "") +
    (items.length > 1
      ? items
          .map((v, i) =>
            btn(
              "entry:" + i,
              i + 1 + " · " + (typeof v.raw === "string" ? esc(v.raw) : T[v.trigger]),
              i === sel.e ? "active" : "quiet",
              "",
              'draggable="true" data-drop="entry' + i + '"',
            ),
          )
          .join("")
      : "") +
    (active() ? btn("add", ic("plus") + "词条", "flat minor quiet", "添加词条") : "") +
    "</div>"
  );
}
function source(e, addr = "main") {
  if (e.native) return btn("native:" + addr, "查看原生词条", "flat minor");
  return (
    '<div class="source' +
    (wrapSource ? " wrap" : " nowrap") +
    '"><pre aria-hidden="true">' +
    high(e.line) +
    '</pre><textarea rows="1" data-code="' +
    addr +
    '" spellcheck="false" autocomplete="off" autocorrect="off" autocapitalize="off" aria-label="PLScript 单行脚本" placeholder="写入 PLScript" maxlength="' +
    ScriptLimits.length +
    '" wrap="' +
    (wrapSource ? "soft" : "off") +
    '">' +
    esc(e.line) +
    "</textarea></div>"
  );
}
function descriptionField(e) {
  return (
    '<textarea class="wording" rows="1" data-desc="main" maxlength="' +
    (cloud ? 400 : ScriptLimits.description) +
    '" aria-label="词条说明" placeholder="' + (cloud ? "写下词条说明" : "写下词条说明（选填）") + '">' +
    esc(e.desc) +
    "</textarea>"
  );
}
function fitText(x = q("[data-desc]")) {
  if (!x) return;
  x.style.height = "0px";
  x.style.height = x.scrollHeight + 2 + "px";
}
function trigger(e, addr = "main") {
  if (typeof e.raw === "string") return '<span class="caption">原生简写</span>';
  return btn(
    "trigger:" + addr,
    ic("trigger") + T[e.trigger] + ic("down"),
    "trigger",
    "触发时机 · " + T[e.trigger],
  );
}

function times(e) {
  const common =
    sel.d >= 0
      ? [
          ...(attack(place()) ? ["on_dice_hit"] : []),
          "on_clash_win",
          "on_clash_lose",
          "on_clash_draw",
          "on_clash_skip",
        ]
      : active()
        ? ["before_skill_use", "on_skill_use", "after_skill_use"]
        : ["on_battle_start", "on_turn_start", "on_turn_end", "on_duel_start"];
  const t = e.trigger;
  return (
    '<div class="chooseRow times"><span>触发时机</span><div class="pickList">' +
    common.filter((x) => T[x]).map((x) => choice("quick:" + x, T[x], x === t)).join("") +
    btn(
      "trigger:main",
      (common.includes(t) ? "更多" : esc(T[t])) + ic("search"),
      "choice otherTime" + (common.includes(t) ? "" : " marked"),
      "查找全部触发时机",
    ) +
    "</div></div>"
  );
}
function rule() {
  const e = current(),
    host = place();
  if (!e)
    return (
      ruleTabs() +
      '<div class="rule emptyRule">' +
      (skillNow().description && sel.d === -1
        ? '<p class="info" style="white-space:pre-line">' + esc(skillNow().description) + "</p>"
        : "") +
      times({ trigger: "" }) +
      '<div class="ruleBar">' +
      btn("write", ic("pen") + "直接写 PLScript", "outline minor") +
      btn("exampleMenu", "使用配方", "flat minor") +
      "</div></div>"
    );
  const short = typeof e.raw === "string";
  return (
    ruleTabs() +
    '<section class="rule">' +
    (short ? "" : times(e)) +
    '<div class="ruleTop spread"><div class="row flexwrap">' +
    (short
      ? '<span class="quiet">原生简写</span>'
      : btn("subject", "主体 · " + esc(subjects[e.subject]) + ic("down"), "flat quiet", "选择触发主体") +
        (showSubject
          ? '<div class="pickList">' +
            Object.entries(subjects)
              .map(([k, v]) => choice("setSubject:" + k, v, k === e.subject))
              .join("") +
            "</div>"
          : "")) +
    (e.raw?.when ? btn("gate", "附加条件", "flat quiet") : "") +
    ((e.damage_part ?? e.raw?.operation?.damage_part)
      ? '<span class="origin">程序伤害</span>'
      : e.raw?.damage_part ? '<span class="origin">伤害展示</span>' : "") +
    '</div><div class="row">' +
    (host.entries.length > 1
      ? tool("entryLeft", "left", "前移词条", "mini") + tool("entryRight", "right", "后移词条", "mini")
      : "") +
    tool("entryMenu", "more", "词条操作", "mini") +
    '</div></div><div class="sentence" id="sentence"><label><span class="caption">词条说明</span>' +
    (short ? "<div>" + esc(e.raw) + "</div>" : descriptionField(e)) +
    "</label></div>" +
    (e.native
      ? '<div class="cluster">' + source(e) + btn("convert", "改用 PLScript", "outline") + "</div>"
      : '<div class="codeWrap"><div class="spread codeBar"><div class="row">PLScript</div><div class="row">' +
        btn(
          "wrap",
          wrapSource ? "自动折行" : "横向滚动",
          "flat mini",
          "切换显示方式 · 脚本始终为单行",
          'aria-pressed="' + wrapSource + '"',
        ) +
        btn("pipeline", "管道", "flat mini" + (pipeVisible ? " onPaper" : ""), "展开并编辑每一节") +
        btn("pipe", ic("plus") + "命令", "flat mini", "在光标处加入命令") +
        tool("copy", "copy", "复制单行脚本") +
        "</div></div>" +
        source(e) +
        '<div id="pipeView"></div></div><div id="try">' +
        tryUI(e) +
        "</div>") +
    "</section>"
  );
}
function tryUI(e) {
  const open = testing || variant === "C",
    ext = e.line.includes("Stat.HandCount") || e.line.includes("Effect.Energy");
  return (
    '<div class="ruleBar">' +
    (variant === "C"
      ? ""
      : btn("trial", ic(open ? "down" : "play") + (open ? "收起试算" : "试算"), "outline minor")) +
    btn("exampleMenu", "常用配方", "flat minor") +
    '<span class="grow"></span>' +
    (ext ? btn("explain", "样稿扩展 · 查看原生写法", "quietLink") : "") +
    "</div>" +
    (open ? trialContent(e) : "")
  );
}
function trialContent(e) {
  const res = trial(e.line),
    s = e.line,
    hasHand = s.includes("Stat.HandCount"),
    hasEnergy = s.includes("Effect.Energy");
  let controls = [];
  function testN(k, label, max = 99) {
    return (
      '<div class="testAttr"><div class="quiet">' +
      label +
      "</div>" +
      nudge("test." + k, test[k], 0, max, label) +
      "</div>"
    );
  }
  if (hasHand) controls.push('<div class="row">' + testN("hand", "己方手牌", 50) + "</div>");
  for (let fx of ["Burn", "Tremor"])
    if (s.includes("Effect." + fx)) {
      const uses = (t) => segments(s).some((v) => v.includes("Effect." + fx) && v.includes(t));
      if (uses("@S")) controls.push(testN("self" + fx, "自身" + effects[fx], fx === "Burn" ? 999 : 20));
      if (uses("@T"))
        controls.push(testN(fx.toLowerCase(), "目标" + effects[fx], fx === "Burn" ? 999 : 20));
    }
  if (s.includes("Status.TurnCount")) controls.push(testN("turn", "当前回合", 999));
  if (s.includes("Stat.Speed"))
    controls.push(testN("speed", "自身速度"), testN("otherSpeed", "目标速度"));
  if (s.includes("@S Stat.HP") || s.includes("Heal")) controls.push(testN("hp", "自身生命", actor().hp));
  if (s.includes("Operate Damage") || s.includes("@T Stat.HP"))
    controls.unshift(testN("enemy", "目标生命", 999));
  if (hasEnergy) controls.push(testN("energy", "自身能源"));
  const output = res.rows
    .map(
      ([key, b, a, to, wait]) =>
        '<div><span class="quiet">' +
        (to === "@S" && faction() ? "阵营代表" : targets[to] || "") +
        esc(key) +
        (wait ? " · 预约" : "") +
        '</span><div class="amount" style="display:flex"><strong>' +
        b +
        "</strong>" +
        ic("arrow") +
        '<strong class="after">' +
        a +
        "</strong>" +
        (key === "能源" ? ic("energy", "after") : "") +
        "</div></div>",
    )
    .join("");
  let body = !res.valid
    ? '<p class="warn minor">' + esc(res.error) + "</p>"
    : '<div class="targetStats">' +
      (controls.join("") || '<span class="minor">' + T[e.trigger] + "</span>") +
      '</div><div class="meter"></div><div class="output">' +
      (output || '<span class="minor">' + esc(res.events.at(-1)?.[1] || "等待输入") + "</span>") +
      "</div>";
  return (
    '<section class="trial"><div class="spread trHead"><div class="row sectionName">' +
    ic("trial") +
    (cloud ? '本地估算 · 完整试算请展开管道' : '即时试算') + '</div><div class="row">' +
    (res.valid
      ? '<span class="' +
        (res.cond === false ? "quiet" : "live") +
        '">' +
        (res.cond === null ? "已计算" : res.cond ? "条件成立" : "条件不成立") +
        "</span>"
      : "") +
    tool("retry", "reset", "重置试算条件", "mini") +
    btn("replay", ic("play") + "推演", "flat minor onPaper", "逐节查看结算 · Ctrl Enter") +
    '</div></div><div class="trialLine">' +
    body +
    "</div>" +
    note("只演算当前脚本。未加载整场战斗的护盾、被动和触发条件。") +
    "</section>" +
    (variant === "C" ? trace(res) : "")
  );
}
function trace(res) {
  return (
    '<div class="trace">' +
    res.events
      .map(([part, val], i) =>
        btn("locate:" + i, "<b>" + esc(part) + "</b><span>" + esc(val) + "</span>"),
      )
      .join("") +
    "</div>"
  );
}

function editPane(focus = false) {
  return (
    '<div class="desk' +
    (focus ? " focusDesk" : "") +
    '"><div class="work">' +
    (focus
      ? '<div class="ruleBar focusLine">' +
        btn("actorMenu", esc(faction() ? pack().name : actor().name), "flat") +
        btn("pickSkill", esc(skillNow().name) + ic("down"), "flat") +
        btn("mode:A", "返回编辑", "flat quiet") +
        "</div>" +
        (active() ? dieTabs() : "")
      : contextRow() + skillHead() + slots()) +
    rule() +
    "</div></div>"
  );
}
function variantA() {
  return ide();
}
