const manual = [],
  refs = (group, key, help, line = "", trigger = "", subject = "") =>
    manual.push({ group, key, help, line, trigger, subject });
examples.forEach(([name, line, tr]) =>
  refs(
    "配方",
    name,
    T[tr] + (line === handLine ? " · 样稿扩展，可导出原生词条" : " · 替换当前词条的时机和脚本"),
    line,
    tr,
  ),
);
const branch =
    "Get @S Stat.HP | Check Val < 6 | True: | Operate Heal 2 | False: | Operate Shield 1 | Check-End",
  loop =
    "Get @T-A Char.List -> List-Foes | Loop [List-Foes] -> Inst1 | Apply Effect.Burn +1 -> Inst1 | Loop-End";
const rules = [
  ["Get", "从对象读取字段。未写目的变量时，结果进入相应类型的裸值。", "Get @S Stat.HP"],
  ["Set", "声明命名变量或赋值。未赋值时是 None。", "Set Val-Base = 1"],
  ["Val", "只存数值。裸运算覆盖 Val，写入命名变量时保留 Val。", "Get @T Effect.Burn | Val / 8 -> Val-N"],
  ["Bool", "布尔变量可直接用于 If 或 Check。", "Set Bool-Ready = True | Operate Draw 1 If Bool-Ready"],
  ["Inst", "保存一个对象实例。", "Get @C Target:Select -> Inst-Target"],
  ["List", "列表可以存实例或编号。", "Get @T-A Char.List -> List-Foes"],
  ["None", "空值。清除一项状态时同样需要等号。", "Set State.WoundDisplayBoost = None -> @T"],
  ["State.", "角色、卡牌或骰子的持久状态，明确写入哪个对象。", "Set State.Ready = True -> @C"],
  ["Turn.", "只在当前回合有效的状态。", "Set Turn.Used = True -> @S"],
  ["Apply", "对指定目标增减层数或数值，数量带正负号。", "Apply Effect.Burn +2 -> @T"],
  ["Operate", "执行内置操作。治疗、伤害、抽牌等都在「操作」分类。", "Operate Heal 1 -> @S"],
  ["Spend", "按可用层数扣除资源，结果用 Log 取回。", "Spend @S Effect.Burn 2"],
  ["Spend:Full", "不足时一层也不扣。", examples[6][1]],
  ["All", "使用目标持有的全部层数。", "Spend @S Effect.Burn All"],
  ["Transfer", "把来源持有的效果转移到箭头指向的目标。", "Transfer @S Effect.Burn All -> @T"],
  ["Log", "取上一步的执行结果。写入变量时可省略箭头。", "Spend @S Effect.Burn 2 | Log -> Val-N"],
  ["If", "只限制所在的这一节。", "Get @S Stat.HP | Operate Heal 2 If Val < 5"],
  ["Check", "引入多节判断。用 Check-End 收束。", branch],
  ["True:", "引入条件成立的分支。", branch],
  ["False:", "可以只写否定分支。", "Get @S Stat.Alive | Check Bool | False: | Cancel | Check-End"],
  ["Check-End", "结束最近一层分支。", branch],
  ["Loop", "方括号内是次数或列表，箭头接住这一项。", loop],
  ["Loop-End", "回到循环头。循环完成后往右继续。", loop],
  ["Break", "立即退出当前循环。", "Loop [3] | Operate Draw 1 | Break | Loop-End"],
  [
    "Continue",
    "跳过本次循环剩余的步骤。",
    "Loop [3] | Get @S Stat.HP | Check Val >= 5 | True: | Continue | Check-End | Operate Heal 1 | Loop-End",
  ],
  [
    "Cancel",
    "终止当前脚本后续步骤。已经产生的效果保留。",
    "Get @S Stat.HP | Check Val >= 8 | True: | Cancel | Check-End | Operate Heal 2",
  ],
  ["Min", "取较小值。仅在紧邻上一步产生裸数值时可省略 Val。", "Get @T Effect.Burn | Min 3"],
  ["Max", "取较大值，可用作下限。", "Get @T Effect.Burn | Max Val, 1"],
  ...["Round-Down", "Round-Up", "Round", "Abs"].map((x, i) => [
    x,
    ["向下取整", "向上取整", "四舍五入", "绝对值"][i] + "。",
    i === 3 ? "Get @S [Effect.Light - Effect.Dark] | Abs" : "Get @T Effect.Burn | Val / 8 | " + x,
  ]),
  ["Adjust", "只在对应结算窗口调整数值。带正负号为增减，不带则指定新值。", "Adjust FinalScore +2"],
  ["Credit", "为伤害注明来源名。", "Operate Damage.Normal 2 -> @T Credit CoreBreak"],
  ["%MaxHP", "取目标生命上限的百分比。", "Operate Heal 10%MaxHP -> @S"],
  ["Add-Item", "追加一项到列表。", "Set List-Foes | Add-Item @T -> List-Foes"],
  ["Add-Item:0", "把这一项放到列表首位。", "Set List-Foes | Add-Item:0 @T -> List-Foes"],
  ["Remove-Item", "从列表移除一项。", "Get @T-A Char.List -> List-Foes | Remove-Item @T -> List-Foes"],
  ["Find", "查找对象的效果或名单内的实例。", "Find Effect.Burn in @T -> Val-N"],
  [
    "Get-Instance:ID",
    "将本次脚本里的数字编号还原成实例。",
    "Get @T-A Char.List:ID -> List-Ids | Loop [List-Ids] -> Val1 | Get-Instance:ID Val1 -> Inst1 | Loop-End",
  ],
  [
    ".extract",
    "展开已定义的名单，用作目标。",
    "Get @T-A Char.List -> List-Foes | Apply Effect.Burn +1 -> List-Foes.extract",
  ],
  ["Run", "在左下「公共段与选项」中新建 Gift，正文填 Operate Draw 1。词条里写 Run Gift，抽一张牌后继续下一节。", "Run Gift"],
  ["Choose", "打开已定义的固定选项。请先在词条库中定义同名选项组。", "Choose Bonus"],
  ["Publish", "发出命名事件。", "Publish Spark"],
  ["On", "在脚本中等待匹配事件，接着执行后续管道。", "On Dice.Hit: | Operate Heal 1"],
  ["Before", "等到指定事件结算前。", examples[3][1]],
  ["After", "等到指定事件结束。", "After Dice.Hit: | Operate Shield 1"],
  ["Dice.Hit:", "命中事件。时机前缀决定继续执行的位置。", examples[3][1]],
  ["After Turn +1", "只预约前面这一节操作，下回合执行。", "Apply Effect.Haste +2 -> @S After Turn +1"],
  ["After Duel +1", "只预约前面这一节操作，下次交锋执行。", "Operate Shield 1 After Duel +1"],
];
rules.forEach((v) => refs("命令", ...v));
[
  ["|", "把相邻的步骤连成一条管道。", "Get @T Effect.Burn | Min 3"],
  ["->", "指向接收结果的变量或效果的目标。", "Get @S Stat.HP -> Val-Life"],
  ["=", "在 Set 中指定初值或改写状态。", "Set Val1 = 3"],
  ["[]", "同一对象上的字段可以在 Get 方括号内计算。", "Get @T [Effect.Burn + Effect.Tremor]"],
  ["[ ] [ ]", "按位置配对多个效果和数量。", "Apply [Effect.Weakness, Effect.DamageDown] [+3, +1] -> @T"],
  ["in", "判断值是否在指定列表中。", "Get @S Stat.HP | Val in [1, 2, 3]"],
  ["&&", "两项都成立。", "Get @S Stat.HP | Val > 0 && Val <= 5"],
  ["||", "至少一项成立。", "Get @S Stat.HP | Val < 3 || Val > 10"],
  ["??", "只在读到空值时使用备用值。", "Get @S State.Count ?? 0"],
  ["===", "严格比较对象是否为同一个实例。", "Get @C Target:Select -> Inst1 | Inst1 === @T"],
  ...Object.keys(compare).map((op) => [
    op,
    compare[op] + "。独立比较产出 Bool。",
    "Get @S Stat.HP | Val " + op + " 3",
  ]),
  ...["+", "-", "*", "/"].map((op, i) => [
    op,
    ["加法", "减法，运算符两侧留空格", "乘法", "除法，按需另接取整"][i] + "。",
    "Get @S Stat.HP | Val " + op + " 2",
  ]),
].forEach((v) => refs("符号", ...v));
Object.entries(T).forEach(([k, v]) =>
  refs("触发器", v, k + " · 外层词条的起点。选择后只改时机。", "", k),
);
Object.entries(subjects).forEach(([k, v]) =>
  refs("触发器", v, k + " · 选择触发主体，保留原时机和脚本。", "", "", k),
);
const dest = {
  "@S": "Stat.HP",
  "@T": "Stat.HP",
  "@S-P": "Char.List",
  "@T-P": "Char.List",
  "@S-A": "Char.List",
  "@T-A": "Char.List",
  "@G-A": "Char.List",
  "@C": "Target:Select",
  "@D": "Stat.Level",
  "@T-C": "Template",
  "@T-D": "Stat.Level",
  "@O": "State.Ready ?? False",
  "@G": "Status.TurnCount",
};
eventLessons.forEach(({keyword, title, summary, example, blocks}) => {
  const notes = blocks.filter(text=>!/^(Get|Set|Apply) /.test(text)).map(text=>text.replaceAll("**",""));
  refs("对象", keyword, [title + "。" + summary, ...notes].join(" "), example);
  for (const [i,text] of blocks.entries()) {
    if (/^(Get|Set|Apply) /.test(text) && text !== example)
      refs("对象", keyword + " · " + (i + 1), blocks[i + 1] || title, text);
  }
});
Object.entries(targets).filter(([k]) => Object.hasOwn(dest, k)).forEach(([k, v]) =>
  refs(
    "对象",
    k,
    v +
      (k === "@O"
        ? "。随挂载层变化，角色被动对应角色，技能本体对应卡，骰子词条对应骰子。"
        : k.startsWith("@T")
          ? "。依赖当前目标或对位信息。"
          : ""),
    "Get " + k + " " + dest[k],
  ),
);
const fieldLabels = [
  "存活",
  "角色实例名单",
  "角色编号名单",
  "首枚斩击骰",
  "下一枚骰子",
  "概念护盾",
  "普通护盾",
  "强化护盾",
  "存活",
  "光点",
  "光点上限",
  "最终点数",
  "当前生命",
  "骰子等级",
  "生命上限",
  "对位射程",
  "原始骰子等级",
  "是否重复",
  "速度",
  "当前回合数",
  "选择目标",
  "原始模板",
];
lib.READ.forEach((k, i) =>
  refs(
    "读取",
    k,
    fieldLabels[i] + "。读取结果可用箭头存入命名变量。",
    "Get " +
      (k === "Status.TurnCount"
        ? "@G"
        : k.startsWith("Char")
          ? "@T-A"
          : k.startsWith("Dice") || ["Template", "Target:Select", "Stat.PairedRange"].includes(k)
            ? "@C"
            : [11, 13, 16, 17].includes(i)
              ? "@D"
              : "@S") +
      " " +
      k,
  ),
);
refs(
  "读取",
  "Stat.HandCount",
  "己方手牌数量 · 样稿扩展。此配方可转为原生栈词条。",
  handLine,
  "on_turn_start",
);
const stats = [
  "置卡机会",
  "置卡或换卡机会",
  "基础点数",
  "光点上限",
  "交锋次数",
  "最终点数",
  "等级",
  "下回合费用",
  "本回合费用",
];
lib.STATS.forEach((k, i) =>
  refs(
    "属性",
    k,
    stats[i] + " · 增减指定对象的属性。",
    "Apply " + k + " +1 -> " + ([2, 5, 6].includes(i) ? "@D" : [4, 7, 8].includes(i) ? "@S-P" : "@S"),
  ),
);
Object.entries(effectDict()).forEach(([k, v]) =>
  refs(
    "效果",
    "Effect." + k,
    v +
      (k === "Energy"
        ? " · 样稿扩展，导出时映射为本地能源。"
        : " · 用 Get 读取，Apply 增减，Spend 消耗。"),
    "Apply Effect." +
      k +
      " +1 -> " +
      ("Burn Tremor Weakness ExecutionMark Wound Bind ArmorBreak DamageDown".split(" ").includes(k)
        ? "@T"
        : "@S"),
  ),
);
Object.entries(lib.STATES).forEach(([k, v]) =>
  refs("状态", "State." + k, v + " · 已登记的状态名，读取对象应与写入对象一致。", "Get @S State." + k),
);
const fieldsZH = [
  "实际变化量",
  "上限",
  "伤害骰",
  "选中的角色",
  "伤害量",
  "伤害骰",
  "伤害来源",
  "持有者",
  "当前层数",
  "先前层数",
  "本次数量",
  "损失量",
  "被替换的卡",
];
Object.entries(lib.EVENTS).forEach(([k, v], i) =>
  refs("事件", "@E." + k, fieldsZH[i] + " · " + v + "，需要对应事件在场。", "Get @E." + k),
);
Object.entries(lib.SIGNALS).forEach(([k, v]) =>
  refs("事件", k, "命名事件 · " + v, "On " + k + ": | Operate Shield 1"),
);
Object.entries(lib.pipes).forEach(([k, v]) =>
  refs(
    "续接",
    k + ":",
    "等待 " + (T[v] || v) + " 后继续，变量保留在本次脚本。",
    k + ": | Operate Shield 1",
  ),
);
Object.entries({
  ...lib.windows,
  HitDamage: ["before_dice_hit"],
  "HitDamage.Normal": ["before_dice_hit"],
  "HitDamage.Pierce": ["before_dice_hit"],
  "HitDamage.Concept": ["before_dice_hit"],
}).forEach(([k, v]) =>
  refs(
    "结算",
    "Adjust " + k,
    "适用窗口 · " + v.join(" / "),
    "Adjust " + k + " +1",
    k.startsWith("HitDamage") ? "before_dice_hit" : "BEFORE " + v[0],
  ),
);
Object.entries(lib.CREDITS).forEach(([k, v]) =>
  refs("操作", "Credit " + k, "伤害来源 · " + v, "Operate Damage.Normal 1 -> @T Credit " + k),
);
lib.ACTIONS.forEach((k) =>
  refs(
    "操作",
    "Operate " + k,
    acts[k] + " · 内置操作。",
    "Operate " +
      k +
      (["Stagger", "Ignite", "Destroy", "Repeat", "Hit.Full", "Negate", "Reroll"].includes(k)
        ? ""
        : " 1") +
      (["Repeat", "Hit.Full", "Reroll"].includes(k)
        ? " -> @D"
        : k === "Negate" || k === "Destroy"
          ? " -> @T-C"
          : k.startsWith("Damage") || ["Stagger", "Ignite"].includes(k)
            ? " -> @T"
            : " -> @S"),
  ),
);
const cats = ["全部", ...new Set(manual.map((x) => x.group))];
let category = "全部",
  searchText = "",
  shown = [];
function docs(s = "", cat = "全部") {
  updateContext(true);
  searchText = s;
  category = cat;
  sheet(
    "PLScript 语法手册",
    '<input id="lookup" type="search" class="field" autocomplete="off" placeholder="搜索效果、命令或场景，如 手牌、护盾、回合开始" value="' +
      esc(s) +
      '"><div id="filters" class="cluster"></div><div id="resultCount" class="caption"></div><div id="found"></div>',
    null,
    "",
    "side",
  );
  lookup();
  $("lookup").focus();
  $("lookup").select();
}
function lookup() {
  $("filters").innerHTML = cats
    .map((c, i) => btn("filter:" + i, c, "chip" + (c === category ? " active" : "")))
    .join("");
  let words = searchText.toLowerCase().trim().split(/\s+/);
  shown = manual
    .map((x, i) => [x, i])
    .filter(
      ([x]) =>
        (!cloud || (!/Stat\.HandCount|Effect\.Energy\b|样稿扩展/.test([x.line,x.key,x.help].join(" ")) && (!x.trigger || T[x.trigger]))) &&
        (category === "全部" || x.group === category) &&
        (x.group !== "效果" || searchText.trim() || scoreEffect(effectRecord(x.key), "") < 99) &&
        words.every((w) =>
          matchingText([x.key, x.help, x.line, x.trigger, T[x.trigger], x.group].join(" "), w),
        ),
    );
  if (searchText.trim()) {
    const rank = ([x]) =>
      x.key.toLowerCase() === searchText.trim().toLowerCase()
        ? 0
        : words.every((w) => x.key.toLowerCase().includes(w))
          ? 1
          : words.every((w) => x.line.toLowerCase().includes(w))
            ? 2
            : 3;
    shown.sort((a, b) => rank(a) - rank(b));
  }
  $("resultCount").textContent = shown.length + " 条匹配 · " + manual.length + " 条索引 · 选取后可以撤销";
  $("found").innerHTML =
    shown
      .map(
        ([x, i]) =>
          '<div class="dictItem"><div class="spread"><b class="mono">' +
          esc(x.key) +
          '</b><span class="caption">' +
          x.group +
          '</span></div><div class="info">' +
          esc(x.help) +
          "</div>" +
          (x.line ? '<code class="popupCode">' + high(x.line) + "</code>" : "") +
          '<div class="row">' +
          (x.line ? tool("copyRef:" + i, "copy", "复制脚本") : "") +
          btn(
            "use:" + i,
            (x.trigger
              ? "使用" + (x.line ? "配方 · " + T[x.trigger] : "此时机")
              : x.subject
                ? "设为触发主体"
                : "使用此例") + ic("right"),
            "flat minor onPaper",
          ) +
          (x.line && !x.trigger ? btn("append:" + i, ic("plus") + "追加", "flat minor") : "") +
          "</div></div>",
      )
      .join("") || '<p class="info">没有匹配项。试试缩短关键词或切换到全部分类。</p>';
  $("found").scrollTop = 0;
  icons($("found"));
}
