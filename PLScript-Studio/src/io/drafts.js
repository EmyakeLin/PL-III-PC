function checkDraft(o) {
  const bad = () => {
      throw Error("草稿数据不完整或格式不符");
    },
    num = (v, h = 999, l = 0) => {
      if (!Number.isInteger(v) || v < l || v > h) bad();
    };
  if (o.format !== "PLScript-Studio/1") bad();
  let p = o.pack;
  safeName(p.name);
  if (
    ![p.status_rules, p.status_entries, p.runs, p.choices].every(structured) ||
    !Array.isArray(p.actors)
  )
    bad();
  function host(s) {
    if (!Array.isArray(s.entries)) bad();
    for (let e of s.entries)
      if (
        !Object.hasOwn(T, e.trigger) ||
        !Object.hasOwn(subjects, e.subject) ||
        typeof e.line !== "string" ||
        /[\r\n]/.test(e.line)
      )
        bad();
  }
  function page(s) {
    safeName(s.name);
    host(s);
    if (!Array.isArray(s.dice) || (s.passive && s.dice.length)) bad();
    if (!s.passive) {
      num(s.cost, 30);
      num(s.range, 3);
    }
    for (let d of s.dice) {
      num(d.level, 6, 1);
      if (!Object.hasOwn(types, d.type)) bad();
      host(d);
      splitDamage(d);
      if (!Array.isArray(d.parts)) bad();
      for (let part of d.parts) {
        num(part.n, 99999);
        num(part.at, 10000);
        if (part.script) host({ entries: [part.script] });
        if (!grades.includes(part.kind)) bad();
      }
      if (d.roll_max != null) num(d.roll_max, 99999, 1);
    }
  }
  page(p.team);
  if (!p.team.passive) bad();
  for (let a of p.actors) {
    num(a.rank, 4);
    num(a.hp, 999, 1);
    safeName(a.name);
    if (!/^[\w-]+$/.test(a.id) || !Array.isArray(a.pages) || !a.pages.length) bad();
    a.pages.forEach(page);
    if (a.sprite) checkSvg(a.sprite.data);
  }
  Object.keys(p.status_rules).forEach(safeName);
  Object.keys(p.status_entries).forEach(safeName);
  for (let item of Object.values(p.choices))
    if (!Array.isArray(item.options) || !item.options.every((o) => typeof o.then?.plscript === "string"))
      bad();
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
