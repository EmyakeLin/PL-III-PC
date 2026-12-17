function draftSyntax(e, path) {
  if (e.stack) {
    try { readStack(e); }
    catch (err) { throw Error(path + " · " + err.message); }
    return;
  }
  if (e.native || !e.line.trim()) return;
  const message = syntaxIssues(e)[0];
  if (message) throw Error(path + " · " + message);
}
function validateLibrary(lib, path) {
  if (!lib) return;
  if (!structured(lib) || (lib.runs != null && !structured(lib.runs)) ||
      (lib.choices != null && !structured(lib.choices))) throw Error(path+" · 公共段或选项格式不符");
  function script(line, title) {
    if (typeof line !== "string") throw Error(title+" · 脚本需要文本");
    draftSyntax({line},title);
  }
  for (const [name,line] of Object.entries(lib.runs || {})) script(line,path+" · Run "+name);
  for (const [name,item] of Object.entries(lib.choices || {})) {
    if (!Array.isArray(item?.options)) throw Error(path+" · 选项需要数组");
    item.options.forEach((option,i) => {
      const title = path+" · Choose "+name+" · 选项 "+(i+1);
      script(option?.then?.plscript, title);
      validateLibrary(option.then,title);
    });
  }
}
function statusPayload(obj, fallback = "") {
  if (!structured(obj)) throw Error("请上传状态规则或创作室卡包");
  const doc = obj.format === "PLScript-Studio/1" ? obj.pack : obj;
  if (!structured(doc)) throw Error("找不到卡包内容");
  let {status_rules:rules, status_entries:rows} = doc;
  if (rules === undefined && rows === undefined) {
    if (obj.format || doc.actors || doc.characters || doc.faction_passives) throw Error("卡包中没有状态定义");
    const {name = fallback, entries = [], ...spec} = doc;
    const key = safeName(name);
    rules = { [key]: spec };
    rows = { [key]: entries };
  }
  if (rules === undefined) rules = {};
  if (rows === undefined) rows = {};
  if (!structured(rules) || !structured(rows)) throw Error("请核对状态规则和词条分组");
  const keys = [...new Set([...Object.keys(rules), ...Object.keys(rows)])];
  for (const key of keys) {
    safeName(key);
    const rule = rules[key], list = rows[key];
    if (Object.hasOwn(rules,key) && !structured(rule)) throw Error(key+" · 状态规则需要对象");
    if (rule?.icon_svg) checkSvg(rule.icon_svg,true);
    if (!Object.hasOwn(rows,key)) continue;
    if (!Array.isArray(list)) throw Error(key+" · 状态词条需要数组");
    list.forEach((item,i) => {
      const path = "状态 "+key+" · 第 "+(i+1)+" 条";
      if (!structured(item) || !structured(item.operation) ||
          typeof item.trigger !== "string" || (item.subject != null && typeof item.subject !== "string") ||
          (item.description != null && typeof item.description !== "string") ||
          ("plscript" in item.operation && typeof item.operation.plscript !== "string"))
        throw Error(path+" · 词条结构不完整");
      draftSyntax(fromSpec(item),path);
      validateLibrary(item.operation,path);
    });
  }
  return { rules, rows, keys };
}
function gameDraft(doc) {
  if (!Array.isArray(doc.characters) || !Array.isArray(doc.faction_passives) ||
      doc.faction_passives.length > 1 || typeof doc.faction !== "string")
    throw Error("请选择创作室导出的卡包或草稿 JSON");
  const p = makePack(doc.faction);
  if (doc.faction_passives.length) p.team=fromSkill(doc.faction_passives[0],true);
  p.status_rules=doc.status_rules ?? {};
  p.status_entries=doc.status_entries ?? {};
  p.actors=doc.characters.map(({passive_skills=[],skills=[],rank,max_hp,...other}) => ({
    ...other, rank:rankIds.indexOf(rank), hp:max_hp,
    pages:[...passive_skills.map(s=>fromSkill(s,true)), ...skills.map(s=>fromSkill(s,false))],
  }));
  return p;
}
function checkDraft(o) {
  const bad = () => { throw Error("草稿数据不完整或格式不符"); };
  if (!structured(o)) bad();
  const p = o.format === "PLScript-Studio/1" ? o.pack : !o.format ? gameDraft(o) : null;
  if (!structured(p) || typeof p.name!=="string" || !Array.isArray(p.actors) ||
      ![p.status_rules,p.status_entries,p.runs,p.choices].every(structured)) bad();
  function host(s,path) {
    if (!Array.isArray(s.entries)) bad();
    s.entries.forEach((e,i) => {
      if (!structured(e) || typeof e.trigger!=="string" || typeof e.subject!=="string" ||
          typeof e.line!=="string" || (e.desc!=null && typeof e.desc!=="string")) bad();
      if (e.native && !(e.stack || structured(e.raw) || typeof e.raw==="string")) bad();
      const title=path+" · 第 "+(i+1)+" 条";
      draftSyntax(e,title);
      if (structured(e.raw?.operation)) validateLibrary(e.raw.operation,title);
    });
  }
  function page(s,path) {
    if (!structured(s) || typeof s.name!=="string" || !Array.isArray(s.dice) ||
        (s.passive && s.dice.length) || (!s.passive && ![s.cost,s.range].every(Number.isInteger))) bad();
    host(s,path);
    s.dice.forEach((d,i) => {
      if (!structured(d) || !Number.isInteger(d.level) || !Object.hasOwn(types,d.type) ||
          (d.parts!=null && !Array.isArray(d.parts))) bad();
      const title=path+" · 第 "+(i+1)+" 骰";
      host(d,title);
      for (const part of d.parts || []) {
        if (!Number.isInteger(part.at) || part.at<0) bad();
        if (part.script) host({entries:[part.script]},title);
        else printedValue(part);
      }
      splitDamage(d);
    });
  }
  page(p.team,"阵营被动");
  if (!p.team.passive) bad();
  for (const a of p.actors) {
    if (!structured(a) || !Number.isInteger(a.rank) || !rankIds[a.rank] || !Number.isInteger(a.hp) ||
        typeof a.name!=="string" || typeof a.id!=="string" || !Array.isArray(a.pages)) bad();
    a.pages.forEach((s,i) => page(s,(a.name||"角色")+" · 第 "+(i+1)+" 页"));
    if (!cloud && !a.pages.length) a.pages.push({...passive(),draft:true});
    if (a.sprite) checkSvg(a.sprite.data);
  }
  statusPayload(p);
  validateLibrary(p,"卡包");
  validateLibrary(p.packLibrary,"共用");
  return p;
}
function importDraft() {
  chooseFile(".json", (s) => {
    const p = checkDraft(parseJSON(s));
    change(() => startPack(p));
    toMain();
    notify("已作为独立草稿打开");
  });
}
function showHelp() {
  sheet(
    "使用帮助",
    note(
      "在左栏选阵营、角色或技能。先选时机，再点「选择第一步」。直接改彩色词块，拖数值、拖圆点排序，点笔改写任一步。词条说明由作者自己写。",
    ) +
      note(
        "在左栏「角色」旁点编辑按钮管理角色资料。点技能名可改名。鼠标拖动数值或用滚轮微调。拖动同类技能或骰子可调整顺序。",
      ) +
      note(
        "本地样稿不联网。关闭前通过 [导出 → 可编辑草稿]保存，之后在卡包菜单重新打开。试算只覆盖部分常用单行效果，未模拟完整战斗。",
      ) +
      [
        ["Ctrl P", "全包查找"],
        ["Ctrl 空格", "补全当前命令"],
        ["Ctrl K", "查语法"],
        ["Ctrl Enter", "试算当前脚本"],
        ["Ctrl S", "导出当前草稿"],
        ["Ctrl Z / Y", "撤销与重做"],
        ["Ctrl V", "向管道末尾粘贴步骤"],
        ["Esc", "关闭面板"],
      ]
        .map(
          ([k, t]) => '<div class="row key"><span>' + t + '</span><b class="hotkey">' + k + "</b></div>",
        )
        .join("") +
      btn("docs", "打开语法手册", "outline"),
  );
}
