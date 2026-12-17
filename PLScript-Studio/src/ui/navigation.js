function histButtons() {
  if (!q('[data-do="undo"]')) return;
  q('[data-do="undo"]').disabled = !canUndo(true);
  q('[data-do="redo"]').disabled = !canUndo(false);
  $("saved").textContent = cloud ? cloud.status() : dirty ? "有未导出的改动" : "";
  if (cloud) actBtn("saveCloud").disabled = !dirty || cloud.saving;
}
function header() {
  $("bar").innerHTML =
    tool("sidebar", "sort", "角色与技能", "topMenu") +
    '<div class="brand">' +
    ic("brand") +
    '<span>PLScript</span></div><i class="divider"></i>' +
    btn(
      "packs",
      ic("cards") + "<span>" + esc(pack().name) + "</span>" + ic("down"),
      "pack flat",
      cloud ? "返回卡包或下载草稿" : "切换、新建或管理卡包",
    ) +
    (pack().sample ? '<span class="caption hideSm">本地副本</span>' : "") +
    '<span class="grow"></span><span class="saved" id="saved" role="status"></span><div class="hist row">' +
    tool("undo", "undo", "撤销 · Ctrl Z") +
    tool("redo", "redo", "重做 · Ctrl Y") +
    '</div><i class="divider"></i>' +
    tool("find", "search", (cloud ? "查找当前角色" : "全包查找") + " · Ctrl P") +
    btn(
      "modes",
      ic("change") + '<span class="hideSm">' + variantNames[variant] + "</span>",
      "flat",
      "切换编辑视图",
    ) +
    btn("docs", ic("book") + '<span class="hideXs">语法手册</span>', "flat", "语法手册 · Ctrl K") +
    btn("preview", ic("eye") + '<span class="hideXs">预览</span>', "flat", "预览当前内容") +
    (cloud ? btn("saveCloud", "保存草稿", "primary", "保存到账号 · Ctrl S") :
      btn("export", ic("out") + "导出", "primary", "导出草稿或游戏卡包"));
  histButtons();
}

function nav() {
  const group = (a, pass) => {
    let items = a.pages
      .map((s, j) => {
        if (!!s.passive !== pass) return "";
        return btn(
          (faction() ? "rolePage:" : "skill:") + j,
          "<u>" +
            esc(s.name) +
            "</u>" +
            (s.draft
              ? '<span class="caption">试写</span>'
              : pass
                ? ""
                : '<span class="caption">' + (s.out_of_combat ? "额外" : s.cost + " 费") + "</span>"),
          "item" + (!faction() && sel.k === j ? " pick" : ""),
          "",
          faction() ? "" : 'draggable="true" data-drop="skill' + j + '"',
        );
      })
      .join("");
    return (
      '<div class="navLabel">' +
      (pass
        ? "角色被动" + (!faction() && variant === "C" ? tool("newPassive", "plus", "添加角色被动", "mini") : "")
        : "技能" + (!faction() && pack().actors[sel.a] ? btn("newExtraSkill", ic("plus") + "额外技能", "flat mini", "新建额外技能", 'style="margin-left:auto"') : "")) +
      "</div>" +
      items
    );
  };
  $("railList").innerHTML =
    (cloud ? sharedNav() : btn("actor:-1", "阵营被动", "item gname" + (faction() ? " pick" : ""))) +
    (cloud && !pack().actors.length ? "" : '<hr><div class="navLabel">角色' +
    tool("manageRoles", "pen", "角色资料与管理", "mini") +
    "</div>") +
    pack()
      .actors.map((a, i) =>
        btn(
          "actor:" + i,
          "<u>" + esc(a.name) + "</u>" + ic("tick"),
          "item gname" + (sel.a === i ? " pick" : ""),
        ),
      )
      .join("") +
    (faction() && !(cloud && pack().actors.length) ? "" : '<div class="sub">' + group(actor(), true) + group(actor(), false) + "</div>") +
    (!cloud && !pack().actors.length && variant === "C"
      ? btn("manageRoles", ic("plus") + "新建角色", "outline")
      : "");
  q("#rail .railEnd").innerHTML =
    (cloud ? opt("reference", "语法词典", "↗") + opt("stackGuide","栈编程教程","↗") : opt("statuses", "状态效果", String(statusKeys().length))) +
    opt("library", "公共段与选项") +
    tool("help", "help", "使用帮助", "mini");
}
function contextRow() {
  return (
    '<div class="contextRow spread"><div class="row"><span class="quiet">' +
    esc(faction() ? pack().name + " / " + scopeTitle() : actor().name) +
    "</span></div>" +
    (effectPage() ? btn("effectSettings","状态设置","flat quiet") : faction() ? btn("aboutTeam", "触发规则", "flat quiet") : "") +
    "</div>"
  );
}
const choice = (doit, txt, on, hint = "") =>
  btn(doit, esc(txt), "choice" + (on ? " marked" : ""), hint, 'aria-pressed="' + !!on + '"');
function skillHead() {
  const s = skillNow();
  return (
    '<div class="spread skillHeader"><div class="row"><div class="chop">' +
    (effectPage() ? effectHeading(s) : titleBtn("skill", s.name, "skillTitle")) +
    "</div>" +
    (effectPage() ? "" : tool("edit:skill", "pen", "重命名", "mini")) +
    (s.draft
      ? '<span class="origin">试写被动</span>'
      : s.out_of_combat
        ? '<span class="origin">战斗外</span>'
        : "") +
    '</div><div class="row">' +
    (active()
      ? '<span class="quiet">费用</span>' + nudge("cost", s.cost, 0, 30, "费用")
      : btn("add", ic("plus") + "词条", "flat minor quiet", "添加词条")) +
    (faction() ? "" : tool("skillMenu", "more", active() ? "技能操作" : "被动操作", "mini")) +
    "</div></div>"
  );
}
