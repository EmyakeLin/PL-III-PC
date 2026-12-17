function statusKeys() {
  return [...new Set([...Object.keys(pack().status_rules), ...Object.keys(pack().status_entries)])];
}
function statuses() {
  sheet(
    "状态效果",
    '<div class="cluster">' +
      btn("createStatus", ic("plus") + "新建状态", "primary") +
      btn("statusImport", ic("imp") + "上传状态 JSON", "outline") +
      btn("statusSvgNew", "上传状态 SVG", "outline") +
      "</div>" +
      note("状态随卡包保存。选择一项可编辑规则、词条或替换 SVG。") +
      '<input id="findEffects" class="field" placeholder="搜索全包状态 · 中文、英文、全拼、首字母" aria-label="搜索状态"><div id="statusList"></div>',
    null,
    "",
    "big",
  );
  filterStatuses();
}
const structured = (v) => v && typeof v === "object" && !Array.isArray(v);
function safeName(n) {
  if (
    typeof n !== "string" ||
    !n.trim() ||
    n.length > 80 ||
    ["__proto__", "prototype", "constructor"].includes(n)
  )
    throw Error("名称不可用");
  return n.trim();
}

let pendingIcon, editingStatus;
function showPendingIcon(icon) {
  pendingIcon = icon;
  const area = $("statusImage");
  if (!area) return;
  area.innerHTML =
    btn("statusSvg:" + editingStatus, icon ? "更换状态 SVG" : "上传状态 SVG", "outline") +
    (icon ? btn("clearIcon", "移除 SVG", "flat") : "");
  area.closest("form").dataset.changed = "1";
  icons(area);
}
function statusEdit(i) {
  let key = statusKeys()[i],
    spec = pack().status_rules[key] || {},
    entries = pack().status_entries[key] || [];
  const { description = "", icon_svg, cap, ...rest } = spec;
  pendingIcon = icon_svg;
  editingStatus = i;
  sheet(
    key || "新建状态",
    (key ? "" : input("key", "", "状态名")) +
      input("description", description, "说明", 1200) +
      input("cap", cap ?? "", "层数上限 · 留空不限", 6) +
      '<div id="statusImage" class="cluster">' +
      btn("statusSvg:" + i, icon_svg ? "更换状态 SVG" : "上传状态 SVG", "outline") +
      (icon_svg ? btn("clearIcon", "移除 SVG", "flat") : "") +
      "</div>" +
      '<label>状态词条 · 保留原生操作与执行顺序<textarea name="entries" spellcheck="false">' +
      esc(JSON.stringify(entries, null, 2)) +
      "</textarea></label>" +
      '<div class="cluster">' +
      btn("statusAppend", ic("plus") + "PLScript 词条", "outline") +
      btn("toggleRules", "其他规则", "flat") +
      '</div><label id="extraRules" hidden>附加规则<textarea name="rules" spellcheck="false">' +
      esc(JSON.stringify(rest, null, 2)) +
      "</textarea></label>" +
      (key ? btn("removeStatus:" + i, "删除状态", "flat danger") : ""),
    (o) => {
      let n = safeName(key || o.key);
      if (!key && statusKeys().includes(n)) throw Error("名称已存在");
      let obj = parseJSON(o.rules),
        en = parseJSON(o.entries);
      if (!structured(obj) || !Array.isArray(en) || !en.every(structured))
        throw Error("请核对规则对象和词条数组");
      if (o.cap && !/^[1-9]\d*$/.test(o.cap)) throw Error("上限须为正整数或留空");
      statusPayload({status_rules:{[n]:obj},status_entries:{[n]:en}});
      change(() => {
        pack().status_rules[n] = {
          ...obj,
          ...(o.cap ? { cap: +o.cap } : {}),
          ...(o.description || Object.hasOwn(spec, "description") ? { description: o.description } : {}),
          ...(pendingIcon ? { icon_svg: pendingIcon } : {}),
        };
        if (en.length) pack().status_entries[n] = en;
        else delete pack().status_entries[n];
      }, true);
      statuses();
      return false;
    },
    "保存",
    "big",
  );
}
function addStatusScript() {
  let x = q("#overlay [name=entries]");
  try {
    let arr = parseJSON(x.value);
    if (!Array.isArray(arr)) throw Error("请先完成当前词条");
    arr.push({ trigger: "on_turn_start", description: "", operation: { plscript: "" } });
    x.value = JSON.stringify(arr, null, 2);
    x.dispatchEvent(new Event("input", { bubbles: true }));
    x.focus();
    let start = x.value.lastIndexOf('""') + 1;
    x.setSelectionRange(start, start);
    x.scrollTop = x.scrollHeight;
  } catch {
    notify("请先检查状态词条格式");
  }
}
function library() {
  const p = pack();
  sheet(
    "公共段与固定选项",
    (cloud ? cloud.library() : note("仅当前卡包可用。写入 Run 或 Choose 时使用这里的英文名。")) +
      btn("newRun", "新建公共段", "outline") +
      '<details><summary>公共段教程 · 定义、调用与迎击示例</summary>' +
      note("1. 点「新建公共段」，英文名填 Gift，脚本填下面这一行，保存。") +
      textBlock("Operate Draw 1 | Operate Shield normal, 2 -> @S") +
      note("2. 在角色被动添加「回合开始时」词条，填入下面的主脚本。手牌至少三张时，先抽一张，再获得两点护盾。") +
      textBlock("Get @S Status.HandCount | Run Gift If Val >= 3") +
      note("3. Run 在调用处执行公共段，正常结束后继续主脚本。触发时机与监听对象由调用的词条决定。改好后请保存角色。") +
      (cloud ? note("这里新建的段随角色草稿保存。要跨角色复用，请在卡包页管理账号公共段。私人段直接用 Run Gift，转正后用 Run 包名.Gift，包名填获批的英文命名空间。") : "") +
      '<details><summary>实战 · 致命失衡时用额外技能迎击</summary>' +
      note("在左侧「技能」旁点「＋额外技能」，命名为「破绽？逗逗你呀」，配置骰子。在这里新建 Counter，填入以下正文。") +
      textBlock("Get @S Status.SkillCards | Loop [List] -> Inst-Card | Get Inst-Card Status.OutOfCombat | Continue If Bool == False | Get Inst-Card Status.Name | Check Inst == \"破绽？逗逗你呀\" | True: | Operate SkillCopy Inst-Card -> @S | Log -> Inst-Copy | Operate InsertSkill respond_to_die -> Inst-Copy | Break | Check-End | Loop-End") +
      note("在角色被动里选择「单方面攻击前」，监听目标 target。主脚本填写下面这一行。") +
      textBlock("Get @S Effect.FatalStagger | Run Counter If Val > 0") +
      note("先找同名的战斗外技能，再把它复制给自己。Log 取回副本，InsertSkill 让副本应对当前攻击骰。若有同名额外技能，只尝试第一张。技能改名时也要修改脚本内的名称。") +
      '</details></details>' +
      Object.entries(p.runs)
        .map(([k, s], i) => opt("runEdit:" + i, "Run " + k, "编辑"))
        .join("") +
      btn("newChoice", "新建选项组", "outline") +
      Object.keys(p.choices)
        .map((k, i) => opt("choiceEdit:" + i, "Choose " + k, "编辑"))
        .join("") +
      (current()?.raw?.operation?.runs || current()?.raw?.operation?.choices
        ? btn("entryLibrary", "查看当前词条自带的定义", "flat")
        : ""),
  );
}
function libraryEdit(choice, index) {
  let group = choice ? "choices" : "runs",
    obj = pack()[group],
    name = Object.keys(obj)[index],
    item = obj[name];
  sheet(
    choice ? "固定选项" : "公共段",
    input("n", name || (choice ? "Bonus" : "Gift"), "英文名") +
      (choice
        ? '<label>选项标题<input class="field" name="title" value="' +
          esc(item?.title || "选择效果") +
          '"></label><label>每行一个选项，名称与脚本之间用等号分开<textarea name="v" spellcheck="false">' +
          esc(
            item?.options.map((o) => o.label + " = " + o.then.plscript).join("\n") ||
              "抽牌 = Operate Draw 1\n护盾 = Operate Shield normal, 2 -> @S",
          ) +
          "</textarea></label>"
        : input("v", item ?? "Operate Shield normal, 2 -> @S", "PLScript", ScriptLimits.length)) +
      (name ? btn("removeLib:" + group + ":" + index, "删除定义", "flat danger") : ""),
    ({ n, v, title }) => {
      n = safeName(n);
      if (!/^[A-Za-z][\w.-]*$/.test(n) || (n !== name && Object.hasOwn(obj, n)))
        throw Error("英文名无效或重复");
      let value = v.trim();
      if (choice)
        value = {
          title,
          options: value
            .split("\n")
            .filter((x) => x.trim())
            .map((s, i) => {
              let j = s.indexOf("=");
              if (j < 1) throw Error("缺少名称或等号");
              return {
                id: "opt" + i,
                label: required(s.slice(0, j)),
                then: { plscript: s.slice(j + 1).trim() },
              };
            }),
        };
      validateLibrary({[group]:{[n]:value}},"卡包");
      change(() => {
        if (name) delete obj[name];
        obj[n] = value;
      }, true);
      library();
      return false;
    },
    "保存",
  );
}
