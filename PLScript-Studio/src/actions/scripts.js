function chooseExample(i) {
  let row = examples[i];
  editLine(row[1], false, row[2]);
}
function runTrace() {
  let e = current();
  if (!e || e.native || variant === "B") {
    notify("先选择一个 PLScript 词条");
    return;
  }
  let r = trial(e.line);
  testing = true;
  refreshTrial();
  sheet(
    "逐节试算",
    note(T[e.trigger] + " · 仅演算当前词条中的常用操作，不运行整场战斗。") +
      trace(r) +
      (r.error ? note(r.error) : "") +
      r.rows
        .map(
          ([k, b, a, to, wait]) =>
            '<div class="spread"><span>' +
            esc((targets[to] || "") + k) +
            (wait ? " · 预约" : "") +
            '</span><b class="monoNow">' +
            b +
            " → " +
            a +
            "</b></div>",
        )
        .join(""),
    null,
    "",
    "big",
  );
}
function commands(el) {
  let options = [
    ["Get @S Stat.HP", "读取自身生命"],
    ["Get @T Effect.Burn", "读取目标烧伤"],
    ["Apply Effect.Burn +1 -> @T", "施加烧伤"],
    ["Operate Draw 1", "抽一张牌"],
    ["Operate Heal 1", "治疗"],
    ["Operate Shield 1", "获得护盾"],
    ["Operate Damage.Normal 1 -> @T", "造成伤害"],
    ["Set Val1 = 1", "设置数值"],
    ["Min 3", "限制上限"],
    ["Round-Down", "向下取整"],
    ["Check Val >= 3 | True: | Operate Draw 1 | Check-End", "条件判断"],
  ];
  menu(
    el,
    options.map(([code, t]) => opt("insert:" + code, t, code)).join("") +
      Object.keys(pack().runs)
        .map((k) => opt("insert:Run " + k, "Run " + k))
        .join("") +
      Object.keys(pack().choices)
        .map((k) => opt("insert:Choose " + k, "Choose " + k))
        .join("") +
      opt("docs", "全部语法与范例", "", "book"),
    true,
  );
}
