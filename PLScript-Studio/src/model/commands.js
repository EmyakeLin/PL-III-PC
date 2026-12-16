function rename(key) {
  if (ProfilePolicy.isProfileField(key)) return;
  let obj = { pack: pack(), name: actor(), title: actor(), skill: skillNow(), desc: current() }[key],
    field = ["desc", "title"].includes(key) ? key : "name",
    lbl = {
      pack: "卡包名称",
      name: "角色名称",
      title: "角色称号",
      skill: active() ? "技能名称" : "被动名称",
      desc: "词条说明",
    }[key];
  sheet(
    "编辑" + lbl,
    input("v", obj[field] || "", lbl, key === "desc" ? 400 : 60),
    ({ v }) => {
      if (!v.trim() && field === "name") throw Error("请填写名称");
      change(() => (obj[field] = v.trim()), true);
    },
    "保存",
  );
}
function startPack(p) {
  dock = "";
  opened = [];
  packs.push(p);
  sel = { p: packs.length - 1, a: p.actors.length ? 0 : -1, k: 0, d: -1, e: 0 };
  testing = false;
}
function required(v) {
  if (!v.trim()) throw Error("请填写名称");
  return v.trim();
}
let chosenRank = 0;
function defaultActor() {
  if (!inRoleScope()) return;
  chosenRank = 0;
  sheet(
    "新建角色",
    input("name", "", "角色名") +
      input("title", "", "称号（可留空）", 60) +
      '<div class="pickList">' +
      ranks
        .slice(0, 4)
        .map((n, i) => choice("createRank:" + i, n, !i))
        .join("") +
      '</div><div class="info" id="rankHint">3 张技能 · 1 次交锋</div>',
    ({ name, title }) => {
      if (!inRoleScope()) return;
      name = required(name);
      change(() => {
        const a = char(name, title, chosenRank);
        a.hp = [9, 12, 18, 18][chosenRank];
        pack().actors.push(a);
        sel.a = pack().actors.length - 1;
        sel.k = sel.e = 0;
        sel.d = -1;
      });
      toMain();
    },
    "创建",
  );
}
