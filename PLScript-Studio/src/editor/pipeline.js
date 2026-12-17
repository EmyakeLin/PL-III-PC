function mountScript(document, window, fetch, location, bridge) {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const code = $("code"),
    modal = $("dialog"),
    body = $("dialogBody"),
    pop = $("popover"),
    side = $("rail");
  const small = matchMedia("(max-width: 900px)"),
    reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const svgNS = "http://www.w3.org/2000/svg";
  function node(name, text = "", cls = "") {
    const el = document.createElement(name);
    el.textContent = text;
    el.className = cls;
    return el;
  }
  function svg(name, attrs = {}) {
    const el = document.createElementNS(svgNS, name);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    return el;
  }
  function icon(name) {
    const el = svg("svg", { "aria-hidden": "true" });
    el.append(svg("use", { href: "#i-" + name }));
    return el;
  }
  function btn(text, action, cls = "", symbol = "") {
    const b = node("button", text, cls);
    b.type = "button";
    if (symbol) b.prepend(icon(symbol));
    b.onclick = action;
    return b;
  }
  function tool(name, action, symbol) {
    const b = btn("", action, "square", symbol);
    b.setAttribute("aria-label", name);
    return b;
  }
  document.querySelectorAll("[data-icon]").forEach((b) => b.prepend(icon(b.dataset.icon)));
  function colorIcon(symbol, cls) {
    const el = icon(symbol);
    el.classList.add(cls);
    return el;
  }
  function animate(el, frames, duration = 210) {
    if (!reduce.matches) el.animate(frames, { duration, easing: "cubic-bezier(.18,.72,.24,1)" });
  }
  function pulse(el) {
    animate(el, [{ transform: "scale(.96)" }, { transform: "scale(1)" }], 170);
  }
  const labels = {
    before_dice_hit: "命中前",
    after_dice_hit: "命中后",
    before_skill_use: "技能使用前",
    on_duel_start: "交锋开始",
    on_duel_end: "交锋结束",
    "BEFORE RESTORE_STATUS_STACKS": "恢复状态层数前",
    "BEFORE PAY_COST": "支付费用前",
    "BEFORE RESOLVE_STATUS_AMOUNT": "状态层数结算前",
    "BEFORE RESOLVE_RANGE_DEFICIT": "射程差结算前",
    "BEFORE RESOLVE_ROLL_VALUE": "掷骰结果结算前",
    "BEFORE RESOLVE_DIE_LEVEL": "骰子等级结算前",

    on_dice_hit: "命中时",
    on_clash_win: "拼点胜利",
    on_clash_lose: "拼点失败",
    on_clash_draw: "拼点平局",
    on_clash_skip: "略过拼点",
    on_skill_use: "使用时",
    on_skill_replaced: "被替换时",
    after_skill_use: "使用后",
    before_dice_use: "骰子使用前",
    after_dice_use: "骰子使用后",
    on_turn_start: "回合开始",
    on_turn_prepared: "回合准备完毕",
    on_battle_start: "战斗开始",
    on_reveal: "揭示时",
    on_character_turn_end: "角色回合结束",
    on_pre_reveal_play: "开牌前出牌",
    "BEFORE RESOLVE_FINAL_SCORE": "最终点数结算前",
    "BEFORE STATUS": "施加状态前",
    "AFTER STATUS": "施加状态后",
    "BEFORE RESOLVE_DAMAGE": "伤害结算前",
    "AFTER DAMAGE": "伤害后",
    "AFTER PAY_COST": "支付费用后",
    owner: "默认对象",
    target: "作为目标",
    source: "作为来源",
    any: "任意对象",
    ally: "友方行动",
    enemy: "敌方行动",
  };
  const commandLabels = {
    Get: "读取",
    Set: "设置",
    Apply: "施加",
    Spend: "消耗",
    "Spend:Full": "足额消耗",
    Transfer: "转移",
    Operate: "执行",
    Check: "判断",
    "True:": "成立",
    "False:": "不成立",
    "Check-End": "结束判断",
    Loop: "循环",
    "Loop-End": "结束循环",
    Continue: "下一项",
    Break: "退出循环",
    Cancel: "结束脚本",
    Log: "上一步回执",
    Run: "执行公共段",
    Choose: "发起选择",
    Publish: "发出事件",
    Adjust: "调整",
    Find: "查找",
    "Get-Instance:ID": "获取实例",
    "Add-Item": "添加项目",
    "Remove-Item": "移除项目",
    "Round-Down": "向下取整",
    "Round-Up": "向上取整",
    Round: "四舍五入",
    Min: "取较小值",
    Max: "取较大值",
    Abs: "取绝对值",
    On: "等待事件",
    Before: "结算前",
    After: "结算后",
  };
  const meanings = {
    ...Object.fromEntries(eventLessons.map((x) => [x.keyword, x.title])),
    "@S": "自身",
    "@T": "目标",
    "@C": "当前卡",
    "@D": "当前骰",
    "@S-P": "己方玩家",
    "@T-P": "目标玩家",
    "@O": "挂载对象",
    "@S-A": "全体友方",
    "@T-A": "目标全体",
    "@G-A": "全场角色",
    "@G": "全局",
    "@T-C": "对位卡",
    "@T-D": "对位骰",
    "Stat.FinalScore": "最终点数",
    "Stat.Speed": "速度",
    "Stat.Level": "骰子等级",
    "Stat.HP": "生命",
    "Stat.MaxHP": "生命上限",
    "Stat.Base": "基础值",
    "Stat.Duels": "交锋",
    "Stat.TurnCost": "当前费用",
    "Shield.Normal": "普通护盾",
    "Shield.Reinforced": "强化护盾",
    "Shield.Concept": "概念护盾",
    "Char.List": "角色列表",
    "Char.List:ID": "角色编号",
    "Status.TurnCount": "回合数",
    Draw: "抽卡",
    Heal: "治疗",
    Shield: "护盾",
    Stagger: "失衡爆发",
    Ignite: "引燃",
    Destroy: "摧毁",
    Damage: "伤害",
    "Damage.Concept": "超穿甲伤害",
    "Damage.Pierce": "穿甲伤害",
    "Damage.Real": "真实伤害",
    "Dice.Next": "下一骰",
    "Target:Select": "选择目标",
    Turn: "回合",
    Duel: "交锋",
    If: "当",
    After: "延迟至",
    Credit: "归属",
    ...commandLabels,
  };
  const drafts = new Map(),
    histories = new Map(),
    collapsed = new Set();
  let meta,
    pack,
    selected,
    filter = "",
    only = false,
    railHidden = false;
  let revision = 0,
    auto = true,
    timer,
    toastTimer,
    current = [],
    trace = [],
    rows = [],
    stepIndex = -1,
    playing = -1,
    playTimer,
    activeSuggestion = 0,
    options = [],
    suggestStart = 0;
  let reportValid = false;
  const clamp = (n, min, max) => Math.max(min, Math.min(max, n));
  const fmt = (v) =>
    typeof v === "number"
      ? String(+v.toFixed(4))
      : v === true
        ? "True"
        : v === false
          ? "False"
          : String(v);
  function notify(text) {
    clearTimeout(toastTimer);
    const t = $("toast");
    t.textContent = text;
    t.hidden = false;
    pulse(t);
    toastTimer = setTimeout(() => (t.hidden = true), 3000);
  }
  async function api(command, data = {}) {
    const hosted = location.pathname.endsWith("/studio/edit");
    const res = await fetch(hosted ? "./api" : "/api", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-PLScript": "editor" },
      body: JSON.stringify({
        command,
        pack: pack?.pack || new URLSearchParams(location.search).get("character"),
        digest: pack?.digest,
        ...data,
      }),
    });
    const result = await res.json();
    if (hosted && res.status === 401 && command === "list") location.replace("./");
    if (!res.ok) throw new Error(result.error || "服务暂时不可用");
    return result;
  }
  function hidePop() {
    pop.hidden = true;
    pop.replaceChildren();
    pop.onkeydown = null;
  }
  function show(title) {
    hidePop();
    hideHints();
    body.replaceChildren();
    body.onkeydown = null;
    $("dialogTitle").textContent = title;
    modal.className = "";
    if (!modal.open) modal.showModal();
    modal.scrollTop = 0;
  }
  $("close").onclick = () => modal.close();
  modal.addEventListener("click", (e) => {
    if (e.target === modal) {
      const r = modal.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
        modal.close();
    }
  });
  function picker(title, items, choose, active, placeholder = "输入名称筛选") {
    bridge.refresh();
    show(title);
    const find = node("input");
    find.placeholder = items.some(([k]) => k.startsWith("Effect.") || /^(target|self)[A-Z]/.test(k))
      ? "中文、英文、全拼或首字母 · 搜全部效果"
      : placeholder;
    find.setAttribute("aria-label", "筛选");
    const box = node("div", "", "options");
    body.append(find, box);
    function refresh() {
      const q = find.value.trim().toLowerCase();
      const filtered = bridge.options(items, q);
      box.replaceChildren(
        ...filtered.map(([k, v, hint, symbol]) => {
          const b = btn(
            "",
            () => {
              modal.close();
              choose(k);
            },
            "option",
          );
          if (symbol) b.append(icon(symbol));
          const words = node("span", v);
          if (hint) words.append(node("small", hint));
          b.append(words);
          if (active === k) {
            b.classList.add("chosen");
            b.append(icon("check"));
          }
          return b;
        }),
      );
      if (!filtered.length) box.append(node("p", "未找到匹配项"));
    }
    find.oninput = refresh;
    refresh();
    find.focus();
    body.onkeydown = (e) => {
      const rows = [...box.querySelectorAll("button")],
        i = rows.indexOf(document.activeElement);
      if (["ArrowUp", "ArrowDown"].includes(e.key)) {
        e.preventDefault();
        rows[clamp(i + (e.key === "ArrowUp" ? -1 : 1), 0, rows.length - 1)]?.focus();
      }
      if (e.key === "Enter" && !e.isComposing && document.activeElement === find) rows[0]?.click();
    };
  }
  function position(anchor) {
    const a = anchor.getBoundingClientRect(),
      r = pop.getBoundingClientRect();
    pop.style.left = clamp(a.left, 8, innerWidth - r.width - 8) + "px";
    pop.style.top =
      clamp(
        a.bottom + r.height > innerHeight - 8 ? a.top - r.height - 7 : a.bottom + 7,
        8,
        innerHeight - r.height - 8,
      ) + "px";
  }
  function floating(anchor, items) {
    hidePop();
    hideHints();
    pop.hidden = false;
    const buttons = items.map(([key, title, action]) =>
      btn(
        title,
        () => {
          hidePop();
          action();
        },
        "floatAction",
        key,
      ),
    );
    pop.append(...buttons);
    position(anchor);
    buttons[0]?.focus({ preventScroll: true });
    pop.onkeydown = (e) => {
      if (["ArrowUp", "ArrowDown"].includes(e.key)) {
        e.preventDefault();
        const d = e.key === "ArrowUp" ? -1 : 1;
        buttons[(buttons.indexOf(document.activeElement) + d + buttons.length) % buttons.length].focus();
      }
      if (e.key === "Escape") {
        hidePop();
        anchor.focus();
      }
    };
  }
  document.addEventListener(
    "pointerdown",
    (e) => {
      if (!pop.hidden && !pop.contains(e.target)) hidePop();
    },
    true,
  );
  window.addEventListener("resize", hidePop);
  function showRail(yes) {
    if (small.matches) {
      side.classList.toggle("shown", yes);
      $("scrim").hidden = !yes;
    } else {
      railHidden = !yes;
      document.querySelector("main").classList.toggle("narrow", !yes);
    }
    $("navToggle").setAttribute("aria-expanded", String(yes));
  }
  $("navToggle").onclick = () => showRail($("navToggle").getAttribute("aria-expanded") !== "true");
  $("scrim").onclick = $("dismiss").onclick = () => showRail(false);
  small.onchange = () => {
    side.classList.remove("shown");
    $("scrim").hidden = true;
    showRail(small.matches ? false : !railHidden);
  };
  small.onchange();
  function currentItem() {
    return drafts.get(selected) || pack?.entries.find((x) => x.id === selected);
  }

  function itemKey(x) {
    return x.key || x.id;
  }
  function allEntries() {
    return [
      ...[...drafts.values()].filter((x) => !x.id),
      ...pack.entries.map((x) => drafts.get(x.id) || x),
    ];
  }
  function actor(x) {
    return x.title.split(" / ")[0] || "共用词条";
  }
  function slotIcon(x) {
    return x.id?.includes("/then")
      ? "judge"
      : (x.id || x.target || "").includes("/dice/")
        ? "die"
        : (x.id || x.target || "").includes("/skills/")
          ? "card"
          : "owner";
  }
  function localized(source) {
    return source.replace(/Effect\.([\w-]+)/g, (_, k) => meta.effects[k] || k);
  }
  function list() {
    if (!pack) return;
    const rail = $("list"),
      q = $("search").value.trim().toLowerCase();
    $("clear").hidden = !q;
    $("actors").replaceChildren(node("span", filter || "全部角色"), icon("down"));
    const items = allEntries().filter(
      (x) =>
        (!filter || actor(x) === filter) &&
        (!only || drafts.has(itemKey(x))) &&
        [x.title, x.trigger, labels[x.trigger], x.desc, x.line, localized(x.line)]
          .join(" ")
          .toLowerCase()
          .includes(q),
    );
    const grouped = new Map();
    for (const x of items) {
      if (!grouped.has(actor(x))) grouped.set(actor(x), []);
      grouped.get(actor(x)).push(x);
    }
    $("count").textContent = items.length;
    $("only").setAttribute("aria-pressed", String(only));
    const frag = document.createDocumentFragment();
    for (const [key, children] of grouped) {
      const open = !collapsed.has(key) || !!q;
      const g = btn(
        "",
        () => {
          if (open) collapsed.add(key);
          else collapsed.delete(key);
          list();
          [...rail.querySelectorAll(".group")]
            .find((el) => el.dataset.actor === key)
            ?.focus({ preventScroll: true });
        },
        "group",
      );
      g.dataset.actor = key;
      g.setAttribute("aria-expanded", String(open));
      g.append(icon("down"), node("b", key), node("small", children.length));
      if (q) g.disabled = true;
      frag.append(g);
      if (!open) continue;
      for (const x of children) {
        const k = itemKey(x),
          parts = x.title.split(" / ");
        const b = btn(
          "",
          () => {
            select(k);
            if (small.matches) showRail(false);
          },
          "entry",
          slotIcon(x),
        );
        b.dataset.key = k;
        const words = node("div");
        words.append(
          node("b", parts.slice(1).join(" / ") || parts[0]),
          node("span", x.desc || labels[x.trigger] || x.trigger),
        );
        b.append(words);
        if (k === selected) {
          b.classList.add("selected");
          b.setAttribute("aria-current", "true");
        }
        if (drafts.has(k)) b.classList.add("draft");
        frag.append(b);
      }
    }
    if (!items.length)
      frag.append(
        node(
          "p",
          only
            ? "没有待保存的草稿"
            : q || filter
              ? "没有匹配的词条"
              : "这个卡包暂时没有 PLScript。点击新增选择挂载位置。",
          "emptyList",
        ),
      );
    const pos = rail.scrollTop;
    rail.replaceChildren(frag);
    rail.scrollTop = pos;
    $("dirty").textContent = drafts.has(selected) ? "已修改" : "";
    $("save").disabled = !drafts.size;
    $("save").querySelector("span").textContent = drafts.size
      ? "保存 " + drafts.size + " 条"
      : "保存修改";
  }
  function centerSelected() {
    const sel = $("list").querySelector(".selected");
    if (!sel) return;
    const outer = $("list").getBoundingClientRect(),
      r = sel.getBoundingClientRect();
    $("list").scrollTop += r.top - outer.top - outer.height * 0.32;
  }
  function select(key) {
    chartDrag = false;
    hideHints();
    hidePop();
    stopReplay();
    clearTimeout(timer);
    selected = key;
    revision++;
    const x = currentItem();
    list();
    $("work").hidden = $("trial").hidden = !x;
    $("empty").hidden = !!x;
    if (!x) return;
    const parts = x.title.split(" / "),
      fresh = !x.id;
    $("actor").replaceChildren(icon(slotIcon(x)), node("span", parts[0]));
    $("host").textContent = parts.slice(2).join(" / ");
    $("name").textContent = parts[1] || parts[0];
    $("description").textContent = x.desc || "";
    $("description").hidden = fresh;
    $("newDesc").hidden = !fresh;
    $("desc").value = x.desc;
    $("rule").replaceChildren();
    for (const [field, name, values] of [
      ["trigger", "触发时机", meta.triggers],
      ["subject", "触发对象", meta.subjects],
    ]) {
      const value = labels[x[field]] || x[field];
      if (!fresh && field === "subject" && x[field] === "owner") continue;
      const el = fresh
        ? btn(value, () =>
            picker(
              name,
              values.map((v) => [v, labels[v] || v]),
              (v) => {
                x[field] = v;
                select(key);
              },
              x[field],
            ),
          )
        : node("span", value);
      if (field === "trigger") el.prepend(icon("clock"));
      if (fresh) el.append(icon("down"));
      el.setAttribute("aria-label", name + " " + value);
      $("rule").append(el);
    }
    code.value = x.line;
    code.scrollTop = 0;
    stepIndex = -1;
    chartAxis = null;
    metric = null;
    samples = null;
    current = [];
    trace = [];
    rows = [];
    $("reset").querySelector("span").textContent = fresh ? "移除" : "还原";
    $("work").scrollTop = $("desk").scrollTop = $("trial").scrollTop = 0;
    $("controls").replaceChildren();
    $("extra").hidden = true;
    $("more").setAttribute("aria-expanded", "false");
    $("plot").replaceChildren();
    $("out").replaceChildren();
    $("chartBox").hidden = true;
    $("trialStatus").textContent = "";
    paint();
    refreshControls();
    validate(0);
    updateHistory();
  }
  function currentPack(name, data, focus) {
    pack = data;
    drafts.clear();
    histories.clear();
    collapsed.clear();
    filter = "";
    only = false;
    $("search").value = "";
    $("pack").replaceChildren(icon("box"), node("span", meta.packs[name] || name), icon("down"));
    const x =
      data.entries.find((e) => e.id === focus) ||
      data.entries.find((e) => e.line.includes("[Effect.Burn + Effect.Tremor]")) ||
      data.entries[0];
    select(x?.id);
    centerSelected();
  }
  async function openPack(name) {
    const data = await api("open", { pack: name });
    if (drafts.size) return notify("请先保存或还原草稿");
    currentPack(name, data);
  }
  $("pack").onclick = () => {
    if (drafts.size) return notify("请先保存或还原草稿，再切换卡包。");
    picker(
      "切换卡包",
      Object.entries(meta.packs).map(([k, v]) => [k, v || k]),
      (n) => openPack(n).catch((e) => notify(e.message)),
      pack?.pack,
    );
  };
  $("actors").onclick = () =>
    picker(
      "筛选角色",
      [["", "全部角色"], ...[...new Set(allEntries().map(actor))].map((n) => [n, n])],
      (v) => {
        filter = v;
        collapsed.delete(v);
        list();
        $("list").scrollTop = 0;
      },
      filter,
    );
  $("search").oninput = () => {
    list();
    $("list").scrollTop = 0;
  };
  $("clear").onclick = () => {
    $("search").value = "";
    list();
    $("search").focus();
  };
  $("only").onclick = () => {
    only = !only;
    list();
  };
  $("start").onclick = () => $("add").click();
  $("add").onclick = () =>
    picker(
      "选择挂载位置",
      pack.targets.map((x) => [x.id, x.title]),
      (id) => {
        const key = "draft-" + crypto.randomUUID(),
          target = pack.targets.find((x) => x.id === id);
        drafts.set(key, {
          key,
          target: id,
          title: target.title,
          trigger: id.includes("/dice/")
            ? "on_dice_hit"
            : id.includes("/skills/")
              ? "on_skill_use"
              : "on_turn_start",
          subject: "owner",
          line: "",
          desc: "",
        });
        only = false;
        filter = "";
        collapsed.clear();
        $("search").value = "";
        select(key);
        centerSelected();
        if (small.matches) showRail(false);
        $("desc").focus();
      },
    );

  let sharedRuns = {};
  function libraryOf(item) {
    return item.library || pack?.libraries?.[item.id] || {};
  }
  function completionLibrary() {
    const local = libraryOf(currentItem());
    return {runs: {...sharedRuns, ...local.runs}, choices: local.choices};
  }
  function runsFor(item) {
    const lib = libraryOf(item);
    return [
      ...Object.keys(lib.runs || {}),
      ...Object.keys(sharedRuns),
      ...Object.keys(lib.choices || {}),
    ];
  }
  async function syncBook() {
    if (meta.hosted) sharedRuns = (await api("book")).book;
  }
  function configureRule() {
    const item = currentItem(),
      key = selected;
    if (!item) return;
    show("词条配置");
    modal.classList.add("reading", "builder");
    const original = libraryOf(item);
    const locked = item.id?.endsWith("/then") || pack?.libraries?.[item.id] === null;
    const box = node("div", "", "builderContent"),
      notice = node("p", "", "error"),
      foot = node("div", "", "row builderFoot");
    body.append(box, notice, foot);
    function line(...children) {
      const r = node("div", "", "row");
      r.append(...children);
      return r;
    }
    function input(parent, label, value = "", hint = "", n = ScriptLimits.length) {
      const l = node("label", label),
        x = node("input", "", "single");
      x.value = value;
      x.placeholder = hint;
      x.maxLength = n;
      x.setAttribute("aria-label", label);
      x.spellcheck = false;
      l.append(x);
      parent.append(l);
      return x;
    }
    function selectBox(parent, label, value, values) {
      const l = node("label", label),
        x = node("select");
      x.setAttribute("aria-label", label);
      for (const [id, desc] of values) x.add(new Option(desc, id, false, id === value));
      l.append(x);
      parent.append(l);
      return x;
    }
    function section(text, comment) {
      box.append(node("h2", text), node("p", comment, "small"));
    }
    let metadata = null;
    if (meta.hosted) {
      section("触发设置", "外层 Entry 决定何时启动。脚本中的 On、Before 和 After 用于等待下一时点。");
      const desc = input(box, "词条说明", item.desc, "填写玩家看到的效果", 400);
      const fields = line();
      box.append(fields);
      const trigger = selectBox(
        fields,
        "触发时机",
        item.trigger,
        meta.triggers.map((t) => [t, labels[t] || t]),
      );
      const subject = selectBox(
        fields,
        "触发主体",
        item.subject,
        meta.subjects.map((t) => [t, labels[t] || t]),
      );
      const damage = selectBox(fields, "伤害段", item.damage_part ? "yes" : "no", [
        ["yes", "是"],
        ["no", "否"],
      ]);
      metadata = () => ({
        metadata: true,
        desc: desc.value.trim(),
        trigger: trigger.value,
        subject: subject.value,
        damage_part: damage.value === "yes",
      });
    }
    const source = input(box, "主脚本", item.line, "Run Cool | Choose Gift");
    function append(pipe) {
      if (!pipe.trim()) return;
      source.value = source.value
        .trim()
        .replace(/\|\s*$/, "")
        .trim()
        ? [
            source.value
              .trim()
              .replace(/\|\s*$/, "")
              .trim(),
            pipe,
          ].join(" | ")
        : pipe;
      source.scrollLeft = source.scrollWidth;
      notify("已追加 " + pipe);
    }
    if (meta.hosted) {
      section("可引用的公共段", "自己的段直接调用。转正段带卡包名。点击「引用」会在主脚本末尾追加一节。");
      const directory = node("div", "", "directory");
      box.append(directory);
      const manage = node("a", "在创作室编辑账号公共段 ↗");
      manage.href = "./";
      manage.target = "_blank";
      manage.rel = "noopener";
      function directoryRows() {
        directory.replaceChildren();
        for (const [k, v] of Object.entries(sharedRuns)) {
          const row = node("div", "", "snippet");
          row.append(
            line(
              node("b", "Run " + k),
              node("span", v.pack + " · v" + v.version, "small"),
              btn("引用", () => append("Run " + k)),
            ),
            node("code", v.line),
          );
          directory.append(row);
        }
        if (!directory.children.length) directory.append(node("p", "还没有可引用的公共段。", "small"));
      }
      const refresh = async () => {
        try {
          await syncBook();
          directoryRows();
        } catch (err) {
          notice.textContent = err.message;
        }
      };
      box.append(line(manage, btn("刷新公共段", refresh)));
      refresh();
    }
    const runs = node("div"),
      menus = node("div");
    function group(parent, cls = "") {
      const g = node("div", "", "snippet " + cls),
        bar = line();
      bar.append(btn("移除", () => g.remove(), "remove"));
      g.append(bar);
      parent.append(g);
      return [g, bar];
    }
    function run(name = "", code = "") {
      const [g, bar] = group(runs);
      const n = input(bar, "段名", name, "Cool", 64);
      bar.append(btn("引用", () => append("Run " + n.value.trim())));
      const s = input(g, "公共段脚本", code, "Operate Shield normal, 2 -> @S");
      g.read = () => [n.value.trim(), s.value.trim()];
      return n;
    }
    function choice(name = "", v = {}) {
      const [g, bar] = group(menus);
      const n = input(bar, "选单名", name, "Gift", 64);
      bar.append(btn("引用", () => append("Choose " + n.value.trim())));
      const opts = line();
      g.append(opts);
      const title = input(opts, "选单标题", v.title || name, "选择一种效果", 240);
      const optional = selectBox(opts, "是否可放弃", v.optional ? "yes" : "no", [
        ["no", "必须选择"],
        ["yes", "允许放弃"],
      ]);
      const desc = input(g, "选单说明", v.description || "", "可留空", 240),
        items = node("div");
      g.append(items);
      function add(o = {}) {
        const [c, h] = group(items, "optionLine");
        const label = input(h, "选项文字", o.label || "", "获得护盾", 240);
        const script = input(c, "选项脚本", o.then?.plscript || "", "Operate Shield normal, 2 -> @S");
        const id = o.id || "opt_" + Math.random().toString(36).slice(2);
        c.read = () => ({
          ...o,
          id,
          label: label.value.trim(),
          then: { ...o.then, plscript: script.value.trim() },
        });
        return label;
      }
      if (v.options) v.options.forEach(add);
      else add();
      g.append(btn("添加选项", () => add().focus()));
      g.read = () => [
        n.value.trim(),
        {
          title: title.value.trim() || n.value.trim(),
          description: desc.value.trim(),
          optional: optional.value === "yes",
          options: [...items.children].map((c) => c.read()),
        },
      ];
      return n;
    }
    if (!locked) {
      section("词条内部段", "只在当前词条内生效。Run 与主脚本共享变量。");
      box.append(
        runs,
        btn("添加内部段", () => run().focus()),
      );
      for (const [k, v] of Object.entries(original.runs || {})) run(k, v);
      section("固定选单", "Choose 交给玩家决定。每项的脚本单独执行，在试算结果里可以点选。");
      box.append(
        menus,
        btn("添加选单", () => choice().focus()),
      );
      for (const [k, v] of Object.entries(original.choices || {})) choice(k, v);
    } else
      box.append(
        node(
          "p",
          "这里保留原有分支结构。请在所属词条配置选单，原生选单可继续在卡包文件中维护。",
          "small",
        ),
      );
    function collect(container) {
      const out = Object.create(null);
      for (const e of container.children) {
        const [name, value] = e.read();
        if (!name || Object.hasOwn(out, name)) throw Error("请检查空白或重复名称。");
        out[name] = value;
      }
      return out;
    }
    const confirm = btn(
      "应用到草稿",
      async () => {
        try {
          confirm.disabled = true;
          const x = { ...item, line: source.value.trim(), ...(metadata ? metadata() : {}) };
          if (!locked) {
            const lib = { runs: collect(runs), choices: collect(menus) };
            if (
              JSON.stringify(lib) !==
              JSON.stringify({ runs: original.runs || {}, choices: original.choices || {} })
            )
              x.library = lib;
          }
          draftSyntax(x,"当前词条");
          validateLibrary(x.library,"当前词条");
          if (key !== selected) return;
          drafts.set(key, x);
          modal.close();
          select(key);
          notify("配置已应用，请保存修改");
        } catch (err) {
          notice.textContent = err.message;
          notice.scrollIntoView({ block: "nearest" });
        } finally {
          confirm.disabled = false;
        }
      },
      "primary",
    );
    foot.append(
      btn("取消", () => modal.close()),
      confirm,
    );
  }
  $("configure").onclick = configureRule;
  function historyState() {
    if (!selected) return null;
    if (!histories.has(selected)) histories.set(selected, { past: [], future: [], last: 0 });
    return histories.get(selected);
  }
  function updateHistory() {
    const h = historyState();
    $("undo").disabled = !h?.past.length;
    $("redo").disabled = !h?.future.length;
  }
  function update(mode = "edit", wait = 220) {
    const x = currentItem(),
      line = code.value;
    if (!x) return;
    if (line !== x.line && mode !== "history") {
      const h = historyState();
      if (mode !== "typing" || Date.now() - h.last > 570 || !h.past.length) {
        h.past.push(x.line);
        if (h.past.length > 120) h.past.shift();
      }
      h.last = mode === "typing" ? Date.now() : 0;
      h.future = [];
    }
    if (x.id && !x.library && !x.metadata && pack.entries.find((e) => e.id === x.id).line === line)
      drafts.delete(selected);
    else drafts.set(selected, { ...x, line, desc: $("desc").value });
    list();
    paint();
    updateHistory();
    refreshControls();
    validate(wait);
  }
  function rewind(key) {
    const h = historyState();
    if (!h?.[key].length) return;
    h[key === "past" ? "future" : "past"].push(code.value);
    code.value = h[key].pop();
    h.last = 0;
    hideHints();
    update("history", 0);
  }
  $("undo").onclick = () => rewind("past");
  $("redo").onclick = () => rewind("future");
  function commitText(value, focus = null) {
    if (value.length > ScriptLimits.length || /[\r\n]/.test(value))
      return notify("请输入一条不超过 " + ScriptLimits.length + " 字符的单行脚本");
    if (value === code.value) return;
    code.value = value;
    hideHints();
    hidePop();
    update("edit", 80);
    if (focus !== null) focusStep(focus, false);
  }
  function highlight(text, where, marked = -1) {
    drawScript(text, where, marked, meta, node);
  }
  function paint() {
    highlight(code.value + " ", $("paint"), stepIndex);
    const h = code.scrollTop;
    code.style.height = "auto";
    code.style.height = Math.min(260, Math.max(92, code.scrollHeight)) + "px";
    code.scrollTop = h;
    $("paint").scrollTop = code.scrollTop;
  }
  code.onscroll = () => {
    $("paint").scrollTop = code.scrollTop;
  };
  function hideHints() {
    $("suggestions").hidden = true;
    options = [];
    code.setAttribute("aria-expanded", "false");
  }
  function hint(force = false) {
    if (code.selectionStart !== code.selectionEnd) return hideHints();
    const prefix = code.value.slice(0, code.selectionStart).match(/[@\w.\p{L}:-]*$/u)[0];
    suggestStart = code.selectionStart - prefix.length;
    if (!prefix && !force) return hideHints();
    const local = code.value.match(/\b(?:Val|List|Inst|Bool)(?:\d+|-[\w-]+)\b/g) || [];
    const declared = authoringOptions(meta, code.value, suggestStart, code.selectionStart, completionLibrary());
    options = bridge.words(declared || [...local, ...runsFor(currentItem()), ...meta.words], prefix);
    activeSuggestion = 0;
    renderHints();
  }
  function renderHints() {
    const box = $("suggestions");
    box.hidden = !options.length;
    code.setAttribute("aria-expanded", String(!!options.length));
    box.replaceChildren(
      ...options.map((w, i) => {
        const n = btn(w, () => complete(i), i === activeSuggestion ? "selected" : "");
        const desc = meaning(w);
        if (desc) n.append(node("small", desc));
        n.onmousedown = (e) => e.preventDefault();
        n.setAttribute("role", "option");
        n.setAttribute("aria-selected", String(i === activeSuggestion));
        return n;
      }),
    );
    if (options.length) {
      const selected = box.children[activeSuggestion];
      if (selected.offsetTop < box.scrollTop) box.scrollTop = selected.offsetTop;
      if (selected.offsetTop + selected.offsetHeight > box.scrollTop + box.clientHeight)
        box.scrollTop = selected.offsetTop + selected.offsetHeight - box.clientHeight;
    }
  }
  function complete(i) {
    code.setRangeText(options[i], suggestStart, code.selectionStart, "end");
    hideHints();
    code.focus({ preventScroll: true });
    update("edit", 20);
  }
  code.oninput = (e) => {
    stepIndex = -1;
    update("typing");
    if (!e.isComposing) hint();
  };
  code.addEventListener("compositionend", () => queueMicrotask(() => hint()));
  code.onclick = () => {
    hideHints();
    const i = current.findIndex((s) => code.selectionStart >= s.from && code.selectionStart <= s.to);
    if (i >= 0) focusStep(i, false);
  };
  code.onblur = hideHints;
  code.onkeydown = (e) => {
    if (e.isComposing) return;
    if (e.key === " " && e.ctrlKey) {
      e.preventDefault();
      hint(true);
      return;
    }
    if (e.key === "Enter" && !e.ctrlKey && !e.metaKey) e.preventDefault();
    if (!options.length) return;
    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault();
      activeSuggestion =
        (activeSuggestion + (e.key === "ArrowDown" ? 1 : -1) + options.length) % options.length;
      renderHints();
    } else if (e.key === "Tab" || (e.key === "Enter" && !e.ctrlKey && !e.metaKey)) {
      e.preventDefault();
      complete(activeSuggestion);
    } else if (["Escape", "ArrowLeft", "ArrowRight"].includes(e.key)) hideHints();
  };
  code.onpaste = (e) => {
    const pasted = e.clipboardData.getData("text");
    if (/[\r\n]/.test(pasted)) {
      e.preventDefault();
      if (/[\r\n]/.test(pasted.trim())) return notify("每次粘贴一条单行脚本。");
      code.setRangeText(pasted.trim(), code.selectionStart, code.selectionEnd, "end");
      update();
    }
  };
  code.addEventListener("beforeinput", (e) => {
    if (e.inputType === "insertParagraph" || e.inputType === "insertLineBreak") e.preventDefault();
  });
  $("desc").oninput = () => {
    const x = currentItem();
    if (x && !x.id) {
      x.desc = $("desc").value;
      list();
    }
  };
  $("reset").onclick = () => {
    const x = currentItem();
    if (!x || !drafts.has(selected)) return;
    if (x.id) {
      if (x.library || x.metadata) {
        drafts.delete(selected);
        histories.delete(selected);
        select(selected);
        return;
      }
      commitText(pack.entries.find((e) => e.id === selected).line);
      return;
    }
    const remove = () => {
      drafts.delete(selected);
      histories.delete(selected);
      select(pack.entries[0]?.id);
      modal.close();
    };
    if (!x.line && !x.desc) return remove();
    show("移除新词条");
    body.append(
      node("p", x.title),
      node("pre", x.line || x.desc),
      btn("移除这条草稿", remove, "primary"),
    );
  };
  $("copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(code.value);
      notify("已复制单行脚本");
    } catch {
      code.select();
      notify("按 Ctrl+C 复制");
    }
  };
  function meaning(token) {
    if (token.startsWith("Effect.")) return meta.effects[token.slice(7)] || "";
    return meanings[token] || "";
  }
  function parsePipes(source) {
    const data = [];
    let depth = 0;
    const parts = scriptPipes(source);
    if (!parts.at(-1).trim()) parts.pop();
    let start = 0;
    for (const raw of parts) {
      const command = raw.trim(),
        from = start + raw.length - raw.trimStart().length;
      const name = command.split(/\s/)[0];
      if (["Check-End", "Loop-End"].includes(name)) depth = Math.max(0, depth - 1);
      data.push({ command, from, to: from + command.length, name, depth });
      if (name === "Loop" || name === "Check") depth++;
      start += raw.length + 1;
    }
    return data;
  }
  function focusStep(i, selectText = true) {
    const step = current[i];
    if (!step) return;
    stepIndex = i;
    [...$("steps").children].forEach((r, k) => r.classList.toggle("active", i === k));
    highlight(code.value + " ", $("paint"), stepIndex);
    if (selectText) {
      code.focus({ preventScroll: true });
      code.setSelectionRange(step.from, step.to);
    }
    const mark = $("paint").querySelector(".marked");
    if (mark && code.scrollHeight > code.clientHeight) {
      const d = mark.getBoundingClientRect(),
        c = code.getBoundingClientRect();
      if (d.top < c.top || d.bottom > c.bottom) code.scrollTop += d.top - c.top - 20;
    }
    $("paint").scrollTop = code.scrollTop;
  }
  function replaceAt(from, to, value, index) {
    commitText(code.value.slice(0, from) + value + code.value.slice(to), index);
  }
  function updatePipe(i, text) {
    replaceAt(current[i].from, current[i].to, text, i);
  }
  function editText(i) {
    const s = current[i];
    show("编辑第 " + (i + 1) + " 步");
    const input = node("input");
    input.value = s.command;
    input.spellcheck = false;
    input.setAttribute("aria-label", "编辑步骤");
    input.className = "single";
    const apply = () => {
      if (!input.value.trim()) return;
      modal.close();
      updatePipe(i, input.value.trim());
    };
    input.onkeydown = (e) => {
      if (e.key === "Enter" && !e.isComposing) apply();
    };
    body.append(input, btn("应用修改", apply, "primary"));
    input.focus();
    input.select();
  }
  function sequenceMutate(f, index) {
    const steps = current.map((s) => s.command);
    f(steps);
    commitText(steps.join(" | "), clamp(index, 0, steps.length - 1));
  }
  const templates = [
    ["读取目标状态", "Get @T Effect.Burn"],
    ["读取多种效果", "Get @T [Effect.Burn + Effect.Tremor]"],
    ["目标选择", "Get @C Target:Select -> Inst-Focus"],
    ["设定数值", "Set Val-N = 1"],
    ["记录状态", "Set State.HasHit = True -> @C"],
    ["施加状态", "Apply Effect.Burn + 1 -> @T"],
    ["延迟施加", "Apply Effect.Weakness + 1 -> @T After Turn +1"],
    ["消耗资源", "Spend:Full @S Effect.Mark 1"],
    ["消耗回执", "Log -> Val-Paid"],
    ["伤害", "Operate Damage.Pierce 1 -> @T"],
    ["治疗", "Operate Heal 1"],
    ["抽牌", "Operate Draw 1"],
    ["护盾", "Operate Shield 1"],
    ["失衡爆发", "Operate Stagger -> @T"],
    ["引燃", "Operate Ignite -> @T"],
    ["向下取整", "Round-Down Val"],
    ["向上取整", "Round-Up Val"],
    ["加法", "Val + 1"],
    ["乘法", "Val * 2"],
    ["除法", "Val / 2"],
    ["数值上限", "Min Val, 3"],
    ["单步条件", "Operate Draw 1 If Val >= 3"],
    ["双分支", "Check Val >= 3 | True: | Operate Draw 1 | False: | Operate Heal 1 | Check-End"],
    [
      "名单循环",
      "Get @T-A Char.List -> List-Enemies | Loop [List-Enemies] -> Inst1 | Apply Effect.Burn + 1 -> Inst1 | Loop-End",
    ],
    ["结束脚本", "Cancel If Val <= 0"],
    ["等待命中", "On Dice.Hit:"],
    ["命中前加伤", "Before Dice.Hit: | Adjust HitDamage +2"],
    ["按生命上限造成伤害", "Operate Damage.Concept 10%MaxHP -> @T Credit CoreBreak"],
    ["下次交锋施加", "Apply Effect.Burn + 1 -> @T After Duel +1"],
    ["命名事件", "Publish Fired"],
  ];
  function appendPipe(index) {
    picker(
      "在管道中插入",
      templates.map(([label, s], k) => [k, label, s]),
      (k) => {
        const parts = segments(templates[k][1]);
        sequenceMutate((arr) => arr.splice(index, 0, ...parts), index);
        $("steps").children[index]?.scrollIntoView({
          block: "nearest",
          behavior: reduce.matches ? "instant" : "smooth",
        });
      },
      null,
      "查找动作、示例、命令",
    );
  }
  $("insert").onclick = () => appendPipe(current.length);
  function stepMenu(anchor, i) {
    const actions = [
      ["edit", "编辑此步", () => editText(i)],
      ["new", "在后面插入", () => appendPipe(i + 1)],
      ["copy", "复制到下一步", () => sequenceMutate((a) => a.splice(i, 0, a[i]), i + 1)],
    ];
    if (i > 0)
      actions.push([
        "up",
        "向前移动",
        () => sequenceMutate((a) => a.splice(i - 1, 0, ...a.splice(i, 1)), i - 1),
      ]);
    if (i < current.length - 1)
      actions.push([
        "down",
        "向后移动",
        () => sequenceMutate((a) => a.splice(i + 1, 0, ...a.splice(i, 1)), i + 1),
      ]);
    actions.push(["trash", "移除此步", () => sequenceMutate((a) => a.splice(i, 1), i)]);
    floating(anchor, actions);
  }

  function mood(s) {
    if (/^(Get|Find)/.test(s)) return ["get", "jade"];
    if (/^(Apply|Transfer)/.test(s)) {
      if (s.includes("Effect.Burn")) return ["burn", "heat"];
      if (s.includes("Deflagration")) return ["burst", "heat"];
      if (s.includes("Tremor")) return ["shock", "violet"];
      if (s.includes("Stat.")) return ["buff", "sea"];
      return ["apply", "sea"];
    }
    if (/^(Operate|Spend|Adjust)/.test(s))
      return [
        /Shield/.test(s) ? "shield" : /Heal/.test(s) ? "heart" : /Draw/.test(s) ? "card" : "bolt",
        "sea",
      ];
    if (/^(Check|True|False|Cancel|Choose|Break|Continue)/.test(s)) return ["judge", "amber"];
    if (s.startsWith("Loop")) return ["loop", "amber"];
    if (/^(On|After|Before) /.test(s)) return ["hour", "amber"];
    if (/^(Set|Log|Run|Publish|Add-Item|Remove-Item)/.test(s)) return ["data", "jade"];
    return ["math", "violet"];
  }
  function valueEditor(anchor, t, i) {
    hidePop();
    pop.hidden = false;
    const wrap = node("div", "", "numEdit");
    const input = node("input");
    input.inputMode = "decimal";
    input.value = t.word;
    input.setAttribute("aria-label", "脚本数值");
    function by(d) {
      input.value = String(Math.max(0, (+input.value || 0) + d));
    }
    function apply() {
      if (!/^\d+(\.\d+)?$/.test(input.value)) {
        input.setAttribute("aria-invalid", "true");
        input.focus();
        return;
      }
      hidePop();
      replaceAt(t.from, t.to, input.value, i);
    }
    input.onkeydown = (e) => {
      if (e.key === "Enter") apply();
      else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        e.preventDefault();
        by(e.key === "ArrowDown" ? -1 : 1);
      }
    };
    wrap.append(
      tool("减少", () => by(-1), "minus"),
      input,
      tool("增加", () => by(1), "new"),
      tool("确定", apply, "check"),
    );
    pop.append(wrap);
    position(anchor);
    input.focus({ preventScroll: true });
    input.select();
  }
  function scrub(b, t, i) {
    let gesture;
    b.onpointerdown = (e) => {
      if (e.button !== 0) return;
      gesture = { x: e.clientX, num: +t.word, moved: false, source: code.value };
      b.setPointerCapture(e.pointerId);
      focusStep(i, false);
    };
    b.onpointermove = (e) => {
      if (!gesture || !b.hasPointerCapture(e.pointerId)) return;
      const d = e.clientX - gesture.x;
      if (!gesture.moved && Math.abs(d) < 5) return;
      gesture.moved = true;
      const decimals = (t.word.split(".")[1] || "").length;
      const val = +Math.max(
        0,
        +t.word + Math.round(d / 7) * (e.shiftKey ? 5 : 1) * Math.pow(10, -decimals),
      ).toFixed(Math.min(8, decimals));
      if (val === gesture.num) return;
      b.classList.add("dragging");
      gesture.num = val;
      b.textContent = val;
      code.value = gesture.source.slice(0, t.from) + val + gesture.source.slice(t.to);
      paint();
    };
    b.onpointercancel = () => {
      if (gesture) {
        code.value = gesture.source;
        b.textContent = t.word;
        paint();
        b.classList.remove("dragging");
        gesture = null;
      }
    };
    b.onpointerup = (e) => {
      if (!gesture) return;
      const g = gesture;
      gesture = null;
      b.classList.remove("dragging");
      if (b.hasPointerCapture(e.pointerId)) b.releasePointerCapture(e.pointerId);
      if (g.moved) {
        e.preventDefault();
        code.value = g.source;
        replaceAt(t.from, t.to, String(g.num), i);
      } else valueEditor(b, t, i);
    };
    b.onclick = (e) => {
      if (e.detail === 0) valueEditor(b, t, i);
    };
    b.onkeydown = (e) => {
      if (["ArrowLeft", "ArrowRight", "ArrowDown", "ArrowUp"].includes(e.key)) {
        e.preventDefault();
        const value = Math.max(0, +t.word + (/Up|Right/.test(e.key) ? 1 : -1));
        replaceAt(t.from, t.to, String(value), i);
        $("steps")
          .querySelector('[data-from="' + t.from + '"]')
          ?.focus({ preventScroll: true });
      }
    };
  }
  function offer(word, step, offset) {
    if (meta.discovery && offset) {
      const from = step.from + offset;
      const declared = authoringOptions(meta, code.value, from, from + word.length, completionLibrary());
      if (declared) {
        if (!declared.length) return null;
        const title = word.startsWith("@") ? "选择对象"
          : word.startsWith("Effect.") ? "选择效果"
          : /^(Status|Char)\./.test(word) ? "选择字段"
          : /^Operate\s+$/.test(step.command.slice(0, offset)) ? "选择动作" : "选择参数";
        return [title, declared];
      }
    }
    if (word.startsWith("@"))
      return [
        "选择对象",
        meta.words.filter(
          (w) =>
            w.startsWith(word.includes("@E.") ? "@E." : "@") &&
            (word.includes("@E.") || !w.includes("@E.")),
        ),
      ];
    if (word.startsWith("Effect."))
      return ["选择效果", Object.keys(meta.effects).map((k) => "Effect." + k)];
    if (/^(Stat|Shield|Status|Char)\./.test(word) && !step.command.startsWith("Operate ")) {
      return [
        "选择字段",
        meta.words.filter((v) =>
          step.name === "Apply" ? v.startsWith("Stat.") : /^(Stat|Shield|Status|Char|Effect)\./.test(v),
        ),
      ];
    }
    if (["==", "!=", ">=", "<=", ">", "<", "==="].includes(word))
      return ["比较条件", ["==", "!=", ">=", "<=", ">", "<", "==="]];
    if (["&&", "||"].includes(word)) return ["条件关系", ["&&", "||"]];
    if (["+", "-", "*", "/"].includes(word))
      return [
        "运算符",
        step.name === "Apply" || step.name === "Adjust" ? ["+", "-"] : ["+", "-", "*", "/"],
      ];
    if (["True", "False"].includes(word)) return ["布尔值", ["True", "False"]];
    if (["Min", "Max"].includes(word)) return ["计算", ["Min", "Max"]];
    if (["Round", "Round-Down", "Round-Up", "Abs"].includes(word))
      return ["处理数值", ["Round", "Round-Down", "Round-Up", "Abs"]];
    if (["Spend:Full", "Spend"].includes(word)) return ["支付方式", ["Spend", "Spend:Full"]];
    if (!meta.discovery && ["Draw", "Heal", "Shield", "Shield.Reinforced", "Shield.Concept"].includes(word))
      return ["选择动作", ["Draw", "Heal", "Shield", "Shield.Reinforced", "Shield.Concept"]];
    if (!meta.discovery && word.startsWith("Damage"))
      return ["伤害类型", meta.words.filter((k) => k === "Damage" || k.startsWith("Damage."))];
    if (/^(Val|List|Bool|Inst)(\d+|-[\w-]+)?$/.test(word)) {
      const type = word.match(/^(Val|List|Bool|Inst)/)[0];
      const pool = [
        ...new Set([
          type,
          ...(code.value.match(new RegExp("\\b" + type + "(?:\\d+|-[\\w-]+)?\\b", "g")) || []),
        ]),
      ];
      if (pool.length > 1) return ["选择变量", pool];
    }
    return null;
  }
  function decorate(holder, step, i) {
    const tokens = step.command.matchAll(
      /"(?:[^"\\]|\\.)*"|@(?:[\w.]|-(?!>))+|===|==|>=|<=|!=|->|\|\||&&|\d+(?:\.\d+)?|[\p{L}_](?:[\w\p{L}.:]|-(?!>))*|[^\s]/gu,
    );
    for (const m of tokens) {
      const w = m[0],
        from = m.index + step.from,
        t = { word: w, from, to: from + w.length };
      if (
        !m.index &&
        commandLabels[w] &&
        !offer(w, step, m.index) &&
        !["True:", "False:", "Check-End", "Loop-End"].includes(w)
      ) {
        holder.append(node("span", commandLabels[w], "verb"));
        continue;
      }
      if (/^\d/.test(w)) {
        const b = btn(w, null, "token number");
        b.dataset.from = from;
        b.setAttribute("aria-label", "第 " + (i + 1) + " 步数值 " + w);
        scrub(b, t, i);
        holder.append(b);
        continue;
      }
      const opt = offer(w, step, m.index),
        brief = meaning(w);
      const label = brief || w;
      const cls = w.startsWith("@")
        ? "object"
        : w.startsWith("Effect.")
          ? "effect"
          : /^(Val|List|Bool|Inst)/.test(w)
            ? "var"
            : /^(If|After|On|Before|Credit|True:|False:)/.test(w)
              ? "condition"
              : "literal";
      if (opt) {
        const b = btn(
          label,
          () => {
            focusStep(i, false);
            picker(
              opt[0],
              opt[1].map((key) => [key, meaning(key) || key, meaning(key) ? key : ""]),
              (k) => replaceAt(t.from, t.to, k, i),
              w,
            );
          },
          "token " + cls,
        );
        b.setAttribute("aria-label", opt[0] + " · " + label);
        if (w === "Effect.Burn") b.prepend(icon("burn"));
        else if (w === "Effect.Tremor") b.prepend(icon("shock"));
        else if (w === "Effect.Deflagration") b.prepend(icon("burst"));
        holder.append(b);
      } else holder.append(w === "->" ? icon("arrow") : node("span", label, cls));
    }
  }
  // Geometry follows the actual controls, including wrapped parameters and nested groups.
  function traceIndex(part) {
    if (part?.pipeIndex === null) return -1;
    return Number.isInteger(part?.pipeIndex)
      ? part.pipeIndex
      : current.findIndex((s) => s.command === part?.command);
  }
  function connect(a, b) {
    const mid = (a.y + b.y) / 2;
    return "M" + a.x + " " + a.y + " C" + a.x + " " + mid + " " + b.x + " " + mid + " " + b.x + " " + b.y;
  }
  function paintRoutes() {
    const layer = $("routes");
    const dots = [...$("steps").querySelectorAll(".dot")].map((d) => ({
      x: d.parentElement.offsetLeft + d.offsetLeft + d.offsetWidth / 2,
      y: d.parentElement.offsetTop + d.offsetTop + d.offsetHeight / 2,
    }));
    const track = dots
      .slice(1)
      .map((d, i) => connect(dots[i], d))
      .join(" ");
    layer.replaceChildren(svg("path", { d: track }));
    if (playing <= 0 || playing >= trace.length) return;
    const i = traceIndex(trace[playing - 1]),
      j = traceIndex(trace[playing]);
    const a = dots[i],
      b = dots[j];
    if (!a || !b || i === j) return;
    // Jump around unvisited branches and show the return path in loops.
    const route =
      j === i + 1
        ? connect(a, b)
        : "M" +
          a.x +
          " " +
          a.y +
          " Q-4 " +
          a.y +
          " -4 " +
          (a.y + Math.sign(b.y - a.y) * 24) +
          " V" +
          (b.y - Math.sign(b.y - a.y) * 24) +
          " Q-4 " +
          b.y +
          " " +
          b.x +
          " " +
          b.y;
    layer.append(svg("path", { d: route, class: "routeActive" }));
    if (reduce.matches) return;
    const spark = svg("circle", { r: "3.3" });
    const motion = svg("animateMotion", {
      path: route,
      dur: "0.83s",
      begin: "indefinite",
      fill: "freeze",
    });
    spark.append(motion);
    layer.append(spark);
    motion.beginElement();
  }
  new ResizeObserver(paintRoutes).observe($("steps"));

  function renderPipes() {
    const box = $("steps"),
      frag = document.createDocumentFragment();
    $("pipeCount").textContent = current.length ? current.length : "";
    for (const [i, s] of current.entries()) {
      const [symbol, tone] = mood(s.command),
        row = node("div", "", "pipe " + tone);
      row.dataset.index = i;
      row.style.setProperty("--indent", String(Math.min(5, s.depth)));
      if (i === stepIndex) row.classList.add("active");
      const dot = btn("", () => focusStep(i), "dot", symbol);
      dot.setAttribute("aria-label", "定位第 " + (i + 1) + " 步");
      const content = node("div", "", "instruction");
      const link = btn(String(i + 1).padStart(2, "0"), () => focusStep(i), "lineNo");
      link.setAttribute("aria-label", "定位原文第 " + (i + 1) + " 步");
      const sentence = node("div", "", "sentence");
      decorate(sentence, s, i);
      if (!s.command) sentence.append(btn("补写这一步", () => editText(i), "muted"));
      const value = node("div", "", "value"),
        more = tool("第 " + (i + 1) + " 步操作", (ev) => stepMenu(ev.currentTarget, i), "more");
      content.append(link, sentence, value, more);
      content.onclick = (e) => {
        if (!e.target.closest("button")) focusStep(i);
      };
      row.append(dot, content);
      frag.append(row);
    }
    if (!current.length) frag.append(btn("选择第一步", () => appendPipe(0), "firstStep", "new"));
    box.replaceChildren(frag);
    $("stepHint").hidden = !current.length;
    requestAnimationFrame(paintRoutes);
  }
  function applyTrace(traces) {
    const box = $("steps");
    for (const row of box.querySelectorAll(".pipe")) {
      row.classList.remove("skipped", "reached");
      row.querySelector(".value").replaceChildren();
    }
    const hits = new Map();
    for (const part of traces) {
      const i = traceIndex(part);
      if (i < 0 || i >= current.length) continue;
      if (!hits.has(i)) hits.set(i, []);
      hits.get(i).push(part);
    }
    if (traces.length && traces === trace) {
      for (const [i, step] of current.entries()) {
        if (!hits.has(i) && !["True:", "False:", "Loop-End", "Check-End"].includes(step.name))
          box.children[i]?.classList.add("skipped");
      }
    }
    for (const [i, records] of hits) {
      const row = box.children[i],
        value = row?.querySelector(".value");
      if (!value) continue;
      const part = records.at(-1),
        prior = traces[traces.indexOf(part) - 1]?.values || {};
      const changed = Object.entries(part.values || {}).filter(([k, v]) => prior[k] !== v);
      const l = changed.at(-1) || Object.entries(part.values || {}).find(([k]) => k === "Val");
      const readable = /^Get|^Set|^Log|^Min|^Max|^Round|^Abs|^Val/.test(part.command) || !!changed.length;
      const text = !part.ran ? "跳过" : l && readable ? l[0] + " = " + fmt(l[1]) : "";
      if (!part.ran) row.classList.add("skipped");
      else row.classList.add("reached");
      const detail = btn(
        "",
        () => {
          show("第 " + (i + 1) + " 步 · 执行记录");
          body.append(node("pre", part.command));
          for (const [j, rec] of records.entries()) {
            body.append(
              node(
                "h3",
                (records.length > 1 ? "第 " + (j + 1) + " 次 · " : "") +
                  (rec.ran ? "已执行" : "条件未满足"),
              ),
            );
            for (const [k, v] of Object.entries(rec.values)) body.append(node("pre", k + " = " + fmt(v)));
            if (!Object.keys(rec.values).length) body.append(node("p", "此时没有已写入的局部变量。"));
          }
        },
        "receipt",
      );
      detail.setAttribute("aria-label", "查看第 " + (i + 1) + " 步执行记录");
      if (text) detail.append(node("span", text));
      else detail.append(icon("check"));
      if (records.length > 1) detail.append(node("small", "×" + records.length));
      value.append(detail);
    }
  }
  function stopReplay() {
    clearTimeout(playTimer);
    if (playing >= 0) requestAnimationFrame(paintRoutes);
    playing = -1;
    $("replay").querySelector("span").textContent = "逐步回放";
    $("replay").querySelector("use").setAttribute("href", "#i-play");
    $("steps")
      .querySelectorAll(".playing")
      .forEach((r) => r.classList.remove("playing"));
  }
  function nextStep() {
    if (playing < 0 || playing >= trace.length) {
      stopReplay();
      applyTrace(trace);
      return;
    }
    const t = trace[playing++],
      i = traceIndex(t);
    $("steps").querySelector(".playing")?.classList.remove("playing");
    if (i >= 0 && i < current.length) {
      focusStep(i, false);
      applyTrace(trace.slice(0, playing));
      const row = $("steps").children[i];
      row.classList.add("playing");
      row.scrollIntoView({ block: "nearest", behavior: reduce.matches ? "instant" : "smooth" });
    }
    requestAnimationFrame(paintRoutes);
    playTimer = setTimeout(nextStep, 850);
  }
  $("replay").onclick = () => {
    if (playing >= 0) {
      stopReplay();
      applyTrace(trace);
      return;
    }
    if (!trace.length) return;
    $("replay").querySelector("span").textContent = "停止回放";
    $("replay").querySelector("use").setAttribute("href", "#i-pause");
    playing = 0;
    nextStep();
  };

  let fields = {},
    inputs = {},
    pins = [],
    chartAxis,
    metric,
    samples = null,
    sampleKey = "",
    sampleVersion = 0;
  function buildInputs() {
    const groups = meta.trialEffects || ["Burn", "Tremor", "FatalTremor", "Wound", "Dance", "Mark"];
    const effects = Array.isArray(groups) ? groups : Object.keys(groups);
    for (const role of ["target", "self"]) {
      const who = role === "target" ? "目标" : "自身";
      for (const k of new Set([...effects, "HP", "MaxHP", "Shield", "Speed"])) {
        const name = role + k,
          title =
            meta.effects[k] || { HP: "生命", MaxHP: "生命上限", Shield: "护盾", Speed: "速度" }[k] || k;
        fields[name] = {
          name,
          title: who + title,
          who,
          effect: k,
          max: ["HP", "MaxHP"].includes(k) ? 100 : 20,
        };
      }
    }
    for (const [key, name] of [
      ["sourceHand", "来源方手牌"],
      ["amount", "当前结算值"],
      ["turn", "当前回合"],
      ["noTarget", "无预选目标"],
    ])
      fields[key] = { name: key, title: name, effect: key, max: key === "noTarget" ? 1 : 20 };
    resetInputs();
  }
  function resetInputs() {
    inputs = {
      sourceHand: 3,
      targetBurn: 7,
      targetTremor: 5,
      selfShield: 4,
      selfSpeed: 8,
      targetSpeed: 5,
      amount: 6,
      targetHP: 75,
      selfHP: 75,
      selfMaxHP: 100,
      targetMaxHP: 100,
      targetWound: 7,
      ...(!meta.discovery ? { selfMark: 5, selfDance: 1 } : {}),
      turn: 1,
    };
    pins = [];
    chartAxis = null;
    metric = null;
    samples = null;
  }
  // Trial controls follow role aliases through selection, lists, IDs and loops.
  // If a role cannot be inferred, offer both sets of inputs and let the engine resolve it.
  function trialRoles(text, bindings) {
    const sink = text.match(/->\s*((?:Inst|List|Val)(?:\d+|-[\w-]+)?)\s*$/)?.[1];
    const sources =
      text.match(/@[A-Za-z]+(?:-[A-Za-z]+)?\b|(?<!\.)\b(?:Inst|List|Val)(?:\d+|-[\w-]+)?\b/g) || [];
    const roles = new Set();
    for (const token of sources) {
      if (token === sink && /^(Get|Loop|Find)/.test(text)) continue;
      if (token === "@G-A") {
        roles.add("target");
        roles.add("self");
      } else if (token.startsWith("@F")) {
        if (inputs.origin === "self") roles.add("self");
        else if (inputs.origin === "other") roles.add("target");
        else {
          roles.add("self");
          roles.add("target");
        }
      } else if (token.startsWith("@T")) roles.add("target");
      else if (token.startsWith("@S")) roles.add("self");
      else if (bindings.has(token)) {
        if (!token.startsWith("Val") || text.startsWith("Get-Instance")) {
          for (const role of bindings.get(token)) roles.add(role);
        }
      } else if (/^(Inst|List)/.test(token)) {
        roles.add("target");
        roles.add("self");
      }
    }
    if (text.includes("Target:Select")) {
      roles.clear();
      roles.add("target");
    }
    if (!roles.size) roles.add(/^Operate Damage/.test(text) ? "target" : "self");
    const destination =
      sink ||
      (/Char\.List/.test(text) ? "List" : /Target:Select|^Get-Instance/.test(text) ? "Inst" : null);
    if (destination && /^(Get|Loop|Find)/.test(text)) bindings.set(destination, [...roles]);
    return [...roles];
  }
  function relevant() {
    const names = new Set(),
      others = new Set(),
      bindings = new Map();
    if (meta.discovery && currentItem()?.trigger?.endsWith(" PAY_COST")) {
      names.add("budget");
      names.add("personal");
    }
    for (const s of parsePipes(code.value)) {
      const text = s.command;
      const roles = trialRoles(text, bindings);
      if (/@F-P\s+Status\.Hand(?:Count)?\b/.test(text)) names.add("sourceHand");
      const bucket = /^(Get|Find|Spend|Transfer)/.test(text) ? names : others;
      for (const [_, k] of text.matchAll(/(?:Effect|Stat|Shield)\.([\w\p{L}]+)/gu)) {
        for (const role of roles) {
          const key = ["Normal", "Reinforced", "Concept"].includes(k) ? role + "Shield" : "";
          bucket.add(fields[role + k] ? role + k : key);
        }
      }
      if (/%MaxHP/.test(text)) names.add(roles.at(-1) + "MaxHP");
      if (/Target:Select/.test(text)) names.add("noTarget");
      if (/@E\.(Amount|Delta|Damage|Stacks)|^Adjust /.test(text)) names.add("amount");
      if (/Status\.TurnCount/.test(text)) names.add("turn");
      if (/^(Operate Shield)/.test(text)) others.add(roles.at(-1) + "Shield");
      if (/^(Operate Heal|Operate Damage)/.test(text)) others.add(roles.at(-1) + "HP");
      if (/\bIgnite/.test(text)) names.add(roles.at(-1) + "Burn");
      if (/\bStagger/.test(text)) names.add(roles.at(-1) + "Tremor");
    }
    if (inputs.noTarget) names.add("noTarget");
    const candidates = [...names, ...others, ...pins].filter((v) => fields[v]);
    if (!candidates.length) candidates.push("targetHP", "selfHP");
    return [...new Set(candidates)];
  }
  function currentValue(k) {
    return inputs[k] ?? 0;
  }
  function control(k) {
    const f = fields[k],
      wrap = node("div", "", "control"),
      head = node("div", "", "row");
    const label = node("label", f.title);
    if (f.effect === "Burn") label.prepend(colorIcon("burn", "heat"));
    if (f.effect === "Tremor") label.prepend(colorIcon("shock", "violet"));
    if (f.effect === "Deflagration") label.prepend(colorIcon("burst", "heat"));
    head.append(label, node("span", "", "grow"));
    wrap.dataset.field = k;
    if (k === "noTarget") {
      const sw = btn("", () => setValue(k, +!currentValue(k), 0), "toggle");
      sw.id = k;
      sw.append(node("i"));
      sw.setAttribute("role", "switch");
      sw.setAttribute("aria-checked", String(!!currentValue(k)));
      label.htmlFor = k;
      head.append(sw);
      wrap.append(head);
      return wrap;
    }
    const input = node("input");
    input.id = k;
    input.inputMode = "numeric";
    input.maxLength = 3;
    input.value = currentValue(k);
    input.autocomplete = "off";
    label.htmlFor = k;
    input.onfocus = () => input.select();
    input.oninput = () => {
      if (/^\d{0,3}$/.test(input.value)) setValue(k, +input.value, 180, true);
      else input.value = currentValue(k);
    };
    input.onblur = () => (input.value = currentValue(k));
    input.onkeydown = (e) => {
      if (["ArrowDown", "ArrowUp"].includes(e.key)) {
        e.preventDefault();
        setValue(k, currentValue(k) + (e.key === "ArrowUp" ? 1 : -1), 40);
      }
      if (e.key === "Enter") {
        input.blur();
        simulate();
      }
    };
    const box = node("div", "", "adjust");
    box.append(
      tool(f.title + "减少", () => setValue(k, currentValue(k) - 1, 45), "minus"),
      input,
      tool(f.title + "增加", () => setValue(k, currentValue(k) + 1, 45), "new"),
    );
    head.append(box);
    const range = node("input");
    range.type = "range";
    range.min = k.endsWith("MaxHP") ? 1 : 0;
    range.max = Math.max(currentValue(k), f.max);
    range.step = 1;
    range.setAttribute("aria-label", f.title + "滑杆");
    range.value = currentValue(k);
    range.style.setProperty(
      "--progress",
      ((range.value - range.min) * 100) / (range.max - range.min) + "%",
    );
    range.oninput = () => setValue(k, +range.value, 65);
    wrap.append(head, range);
    return wrap;
  }
  function originControl() {
    const wrap = node("label", "", "control");
    const select = node("select");
    select.setAttribute("aria-label", "事件来源");
    for (const [value, label] of Object.entries({
      auto:"按时机和主体试算", self:"自身", other:"对方", ally:"友方队友",
      same:"与目标相同", none:"无来源角色",
    })) select.add(new Option(label, value));
    select.value = inputs.origin || "auto";
    select.onchange = () => {
      inputs.origin = select.value;
      sampleVersion++;
      refreshControls();
      validate(0);
    };
    wrap.append(node("span", "事件来源"), select);
    return wrap;
  }
  function refreshControls() {
    const keys = relevant();
    if (!keys.includes(chartAxis) || chartAxis === "noTarget")
      chartAxis = keys.find((k) => k !== "noTarget");
    const showOrigin = /@F\b|Status\.Source\b|\b(?:Run|Choose)\s/.test(code.value);
    if (!showOrigin) delete inputs.origin;
    const signature = [showOrigin, inputs.origin, ...keys].join(",");
    if ($("controls").dataset.keys !== signature || !$("controls").childElementCount) {
      $("controls").dataset.keys = signature;
      $("controls").replaceChildren(...(showOrigin ? [originControl()] : []), ...keys.map(control));
    }
    $("extra").replaceChildren();
  }
  function setValue(k, value, delay = 100, typing = false) {
    inputs[k] = clamp(Math.round(value), k.endsWith("MaxHP") ? 1 : 0, 999);
    const ctrl = $(k);
    if (ctrl) {
      if (k === "noTarget") ctrl.setAttribute("aria-checked", String(!!inputs[k]));
      else {
        const range = ctrl.closest(".control").querySelector("input[type=range]");
        if (!typing) ctrl.value = inputs[k];
        range.max = Math.max(range.max, inputs[k]);
        range.value = inputs[k];
        range.style.setProperty(
          "--progress",
          ((range.value - range.min) * 100) / (range.max - range.min) + "%",
        );
      }
    }
    if (chartAxis === k && samples) placePoint(inputs[k]);
    if (!auto) {
      validate(0);
      return;
    }
    clearTimeout(timer);
    sampleVersion++;
    const token = ++revision;
    stopReplay();
    timer = setTimeout(() => {
      if (token === revision) simulate();
    }, delay);
  }
  $("restore").onclick = () => {
    resetInputs();
    $("controls").replaceChildren();
    refreshControls();
    simulate();
  };
  $("more").onclick = () => {
    picker(
      "添加试算条件",
      Object.values(fields).map((f) => [
        f.name,
        f.title,
        (f.name === "noTarget" ? (currentValue(f.name) ? "开启" : "关闭") : fmt(currentValue(f.name))) +
          (relevant().includes(f.name) ? " · 已显示" : ""),
      ]),
      (key) => {
        if (!pins.includes(key)) pins.push(key);
        if (key !== "noTarget") chartAxis = key;
        refreshControls();
        $(key)?.focus();
        if (reportValid) drawChart();
      },
    );
  };
  function state(text, kind = "") {
    const c = $("check");
    c.className = kind;
    c.replaceChildren();
    if (kind) c.append(icon(kind === "error" ? "error" : "check"));
    c.append(node("span", text));
  }
  function stale() {
    clearTimeout(timer);
    revision++;
    sampleVersion++;
    stopReplay();
    trace = [];
    reportValid = false;
    $("replay").disabled = true;
    $("chartBox").hidden = true;
    $("out").replaceChildren(node("p", "试算查看结算结果。", "small"));
    $("trialStatus").textContent = "";
    applyTrace([]);
  }
  function validate(wait = 220) {
    clearTimeout(timer);
    stopReplay();
    sampleVersion++;
    const version = ++revision;
    current = parsePipes(code.value);
    renderPipes();
    trace = [];
    reportValid = false;
    $("reset").disabled = !drafts.has(selected);
    $("replay").disabled = true;
    $("run").disabled = !code.value.trim();
    if (!code.value.trim()) {
      stale();
      state("按 Ctrl + 空格补全");
      return;
    }
    state("检查中");
    $("trialStatus").textContent = "检查中";
    timer = setTimeout(async () => {
      try {
        const result = await api("check", { edit: currentItem() });
        if (version !== revision) return;
        if (result.steps.length !== current.length) {
          current = result.steps.map((command) => ({
            command,
            name: command.split(" ")[0],
            depth: 0,
            from: code.value.indexOf(command),
            to: code.value.indexOf(command) + command.length,
          }));
          renderPipes();
        }
        state("语法通过", "ok");
        $("run").disabled = false;
        if (auto) simulate();
        else stale();
      } catch (e) {
        if (version === revision) {
          stale();
          state(helpError(e.message), "error");
          badPipe(e.message);
        }
      }
    }, wait);
  }
  function helpError(text) {
    return text
      .replace(/^Pipe (\d+) /, "第 $1 步 ")
      .replace("Unknown field", "未知字段")
      .replace("Unknown operation", "未知操作")
      .replace("Undefined", "尚未定义")
      .replace("Missing value", "缺少数值")
      .replace("Omitted Val requires an immediately preceding bare number", "仅能省略紧邻上一步的数值")
      .replace("Invalid target", "无效对象");
  }
  function badPipe(msg) {
    const match = msg.match(/^(?:Pipe |第 )(\d+)/);
    if (match) $("steps").children[+match[1] - 1]?.classList.add("invalid");
  }
  function renderRows(next) {
    const box = $("out");
    box.replaceChildren();
    const before = rows;
    rows = next.rows;
    for (const [key, from, to] of rows) {
      const item = node("div", "", "result");
      const [subject, detail] = key.includes(" · ") ? key.split(" · ") : ["", key];
      const target = node("div", "", "resultKey");
      if (subject) target.append(node("small", subject));
      target.append(node("span", detail));
      const values = node("div", "", "pair");
      const n = node("strong", fmt(to));
      values.append(node("span", fmt(from)), icon("arrow"), n);
      if (typeof to === "number" && typeof from === "number") {
        values.classList.add(to > from ? "positive" : "negative");
        if (before.find((a) => a[0] === key)?.[2] !== to) pulse(n);
      }
      item.append(target, values);
      box.append(item);
    }
    if (next.choices?.length) {
      const choices = node("div", "", "trialChoice");
      choices.append(node("strong", next.prompt || "试算选择"));
      for (const option of next.choices) choices.append(btn(option.label, () => simulate(option.id)));
      box.append(choices);
    }
    if (next.usage)
      box.append(
        node(
          "p",
          "本次执行 " + next.usage.steps + " 步 · " + next.usage.actions + " 次游戏操作",
          "small",
        ),
      );
    for (const note of next.notes || []) box.append(node("p", note, "small"));
    if (!rows.length && !next.notes?.length)
      box.append(node("p", "面板数值没有变化，可展开步骤查看变量。", "small"));
  }
  async function simulate(pick) {
    if (!currentItem() || !code.value.trim()) return;
    clearTimeout(timer);
    hideHints();
    stopReplay();
    const version = ++revision;
    $("trialStatus").textContent = "正在试算";
    try {
      const res = await api("run", {
        edit: currentItem(),
        inputs,
        pick: typeof pick === "string" ? pick : undefined,
      });
      if (version !== revision) return;
      trace = res.trace;
      reportValid = true;
      $("trialStatus").textContent = "已试算";
      $("trialStatus").classList.add("done");
      $("replay").disabled = !trace.length;
      $("run").disabled = false;
      state("语法通过", "ok");
      renderRows(res);
      applyTrace(trace);
      $("steps")
        .querySelectorAll(".invalid")
        .forEach((n) => n.classList.remove("invalid"));
      if (res.choices?.length) $("chartBox").hidden = true;
      else drawChart();
    } catch (e) {
      if (version !== revision) return;
      stale();
      $("trialStatus").textContent = "未完成";
      $("out").replaceChildren(node("p", helpError(e.message), "error"));
      badPipe(e.message);
      state("检查试算条件与脚本", "error");
    }
  }
  $("run").onclick = simulate;
  $("live").onclick = () => {
    auto = !auto;
    $("live").setAttribute("aria-checked", String(auto));
    if (currentItem()) validate(0);
  };

  function numericKeys(data) {
    return data.flatMap((r) =>
      (r?.rows || [])
        .filter((v) => typeof v[1] === "number" && typeof v[2] === "number")
        .map((v) => v[0]),
    );
  }
  function delta(r, key) {
    const row = r?.rows.find((v) => v[0] === key);
    return row ? +(row[2] - row[1]).toFixed(5) : 0;
  }
  function signed(n) {
    return (n > 0 ? "+" : "") + fmt(n);
  }
  let chartOptions = [],
    chartDrag = false;
  function placePoint(x) {
    if (!samples?.pos || !$("cursor")) return;
    const info =
      samples.pos.find((v) => v.x === x) ||
      samples.pos.reduce((a, b) => (Math.abs(a.x - x) <= Math.abs(b.x - x) ? a : b));
    $("cursor").setAttribute("transform", "translate(" + info.px + " " + info.py + ")");
    $("stem").setAttribute("x1", info.px);
    $("stem").setAttribute("x2", info.px);
    $("stem").setAttribute("y1", info.py);
    $("pointValue").textContent = info.x + " → " + signed(info.y);
    $("graph").setAttribute("aria-valuenow", info.x);
    $("graph").setAttribute("aria-valuetext", $("pointValue").textContent);
  }
  function renderPlot() {
    if (!samples || samples.key !== sampleKey || !reportValid) return;
    chartOptions = [...new Set(numericKeys(samples.series))];
    if (!chartOptions.length) {
      $("chartBox").hidden = true;
      return;
    }
    if (!chartOptions.includes(metric)) {
      metric =
        chartOptions.find((k) => new Set(samples.series.map((res) => delta(res, k))).size > 1) ||
        chartOptions[0];
    }
    const current = currentValue(chartAxis);
    $("chartY").replaceChildren(icon("chart"), node("span", metric.replace(" · ", "") + "增减"));
    $("chartY").disabled = chartOptions.length < 2;
    if (chartOptions.length > 1) $("chartY").append(icon("down"));
    $("chartX").replaceChildren(node("span", fields[chartAxis].title), icon("down"));
    $("chartBox").hidden = false;
    const width = 316,
      height = 146,
      L = 29,
      R = 302,
      T = 17,
      B = 119,
      pts = samples.points;
    const ys = samples.series.map((r) => delta(r, metric)),
      lo = Math.min(0, ...ys),
      hi = Math.max(0, ...ys) || (lo === 0 ? 1 : 0),
      span = hi - lo;
    const pos = pts.map((x, i) => ({
      x,
      y: ys[i],
      px: L + (i * (R - L)) / (pts.length - 1),
      py: T + ((hi - ys[i]) * (B - T)) / span,
    }));
    samples.pos = pos;
    const canvas = svg("svg", {
      id: "graph",
      viewBox: "0 0 " + width + " " + height,
      role: "slider",
      tabindex: 0,
      "aria-valuemin": pts[0],
      "aria-valuemax": pts.at(-1),
      "aria-label": "拖动改变" + fields[chartAxis].title,
    });
    const defs = svg("defs"),
      grad = svg("linearGradient", { id: "area", x1: "0", x2: "0", y1: "0", y2: "1" });
    grad.append(
      svg("stop", { "stop-color": "currentColor", "stop-opacity": ".23", offset: "0%" }),
      svg("stop", { "stop-color": "currentColor", "stop-opacity": ".035", offset: "100%" }),
    );
    defs.append(grad);
    canvas.append(defs);
    const label = (x, y, t, align) => {
      const a = svg("text", { x, y, "text-anchor": align });
      a.textContent = fmt(t);
      canvas.append(a);
    };
    for (const t of new Set([hi, lo, 0])) {
      const y = T + ((hi - t) * (B - T)) / span;
      canvas.append(svg("path", { d: "M" + L + " " + y + "H" + R, class: "gridLine" }));
      label(L - 7, y + 4, t, "end");
    }
    for (const i of [0, Math.floor(pts.length / 2), pts.length - 1]) {
      canvas.append(svg("path", { d: "M" + pos[i].px + " " + T + "V" + B, class: "gridLine" }));
      label(pos[i].px, B + 18, pts[i], "middle");
    }
    const path = pos.map((v, i) => (i ? "L" : "M") + v.px + " " + v.py).join(" ");
    canvas.append(
      svg("path", { d: path + " V " + B + " H " + L + " Z", fill: "url(#area)" }),
      svg("path", { d: path, class: "curve" }),
    );
    for (const point of pos)
      canvas.append(svg("circle", { cx: point.px, cy: point.py, r: "2.1", class: "sampleDot" }));
    canvas.append(svg("line", { id: "stem", y2: B }));
    const cursor = svg("g", { id: "cursor" });
    cursor.append(
      svg("circle", { r: "11", fill: "currentColor", opacity: ".15" }),
      svg("circle", { r: "5.6", class: "liveDot" }),
    );
    canvas.append(cursor);
    function move(e) {
      const rect = canvas.getBoundingClientRect();
      const x = ((e.clientX - rect.left) * width) / rect.width;
      const v = pts[clamp(Math.round(((x - L) / (R - L)) * (pts.length - 1)), 0, pts.length - 1)];
      if (v !== currentValue(chartAxis)) setValue(chartAxis, v, 80);
    }
    canvas.onpointerdown = (e) => {
      if (e.button) return;
      canvas.setPointerCapture(e.pointerId);
      chartDrag = true;
      move(e);
    };
    canvas.onpointermove = (e) => {
      if (chartDrag && canvas.hasPointerCapture(e.pointerId)) move(e);
    };
    canvas.onpointercancel = canvas.onpointerup = () => {
      chartDrag = false;
      if (auto) simulate();
    };
    canvas.onkeydown = (e) => {
      if (["ArrowLeft", "ArrowRight", "ArrowDown", "ArrowUp"].includes(e.key)) {
        e.preventDefault();
        const dir = /Right|Up/.test(e.key) ? 1 : -1;
        const nearest = pos.reduce((a, b) =>
          Math.abs(a.x - currentValue(chartAxis)) <= Math.abs(b.x - currentValue(chartAxis)) ? a : b,
        );
        setValue(chartAxis, pts[clamp(pts.indexOf(nearest.x) + dir, 0, pts.length - 1)], 50);
      }
    };
    const plot = $("plot");
    plot.replaceChildren(canvas);
    placePoint(current);
    animate(
      canvas.querySelector(".curve"),
      [{ strokeDasharray: "0 650" }, { strokeDasharray: "650 650" }],
      430,
    );
  }
  async function drawChart() {
    if (!chartAxis || !reportValid) {
      $("chartBox").hidden = true;
      return;
    }
    const key = JSON.stringify([
      selected,
      code.value,
      chartAxis,
      Object.entries(inputs).filter(([k]) => k !== chartAxis),
    ]);
    const x = currentValue(chartAxis);
    if (samples?.key === key && samples.points.includes(x)) {
      sampleKey = key;
      if ($("chartBox").hidden) renderPlot();
      else placePoint(x);
      return;
    }
    if (chartDrag) return;
    const max = fields[chartAxis].max;
    const count = 17,
      step = Math.max(1, Math.floor(max / (count - 1)));
    const minAllowed = chartAxis.endsWith("MaxHP") ? 1 : 0;
    let origin = clamp(x - 8 * step, minAllowed, 999 - 16 * step);
    const points = Array.from({ length: count }, (_, i) => origin + i * step);
    if (!points.includes(x)) points[clamp(Math.round((x - origin) / step), 0, count - 1)] = x;
    sampleKey = key;
    const ver = ++sampleVersion;
    const payload = { edit: currentItem(), inputs: { ...inputs }, axis: chartAxis, points };
    try {
      const result = await api("sweep", payload);
      if (ver !== sampleVersion || !reportValid || sampleKey !== key) return;
      if (!result.series?.length || result.series.length !== points.length) throw new Error("缺少试算点");
      samples = { key, points, series: result.series };
      renderPlot();
    } catch {
      if (ver === sampleVersion) {
        samples = null;
        $("chartBox").hidden = true;
      }
    }
  }
  $("chartY").onclick = () =>
    picker(
      "观察哪一项变化",
      chartOptions.map((k) => [k, k]),
      (k) => {
        metric = k;
        renderPlot();
      },
      metric,
    );
  $("chartX").onclick = () =>
    picker(
      "拖动时改变什么",
      Object.values(fields)
        .filter((f) => f.name !== "noTarget")
        .map((f) => [f.name, f.title]),
      (k) => {
        chartAxis = k;
        if (!pins.includes(k)) pins.push(k);
        refreshControls();
        drawChart();
      },
      chartAxis,
    );
  $("importDraft").onclick = () => {
    if (!pack || drafts.size) return notify("请先保存或还原当前草稿，再导入。");
    const file = node("input");
    file.type = "file";
    file.accept = ".json,application/json";
    const current = pack;
    file.onchange = async () => {
      const doc = file.files[0];
      if (!doc) return;
      try {
        if (doc.size > 1048576) throw new Error("草稿文件超过 1 MiB。");
        const data = JSON.parse(await doc.text());
        if (data.pack !== current.pack) throw new Error("请先打开导出这份草稿时的角色或卡包。");
        if (!Array.isArray(data.edits) || !data.edits.length || data.edits.length > 256)
          throw new Error("请选择从编辑器导出的草稿。");
        const restored = new Map();
        for (const e of data.edits) {
          const target = e.id
            ? current.entries.find((v) => v.id === e.id)
            : current.targets.find((v) => v.id === e.target);
          if (!target || e.title !== target.title) throw new Error("挂载位置已变动，请核对原草稿。");
          const key = e.id || "draft-" + crypto.randomUUID();
          if (
            restored.has(key) ||
            typeof e.line !== "string" ||
            e.line.length > ScriptLimits.length ||
            /[\r\n]/.test(e.line) ||
            (e.desc!=null && typeof e.desc !== "string")
          )
            throw new Error("草稿存在重复词条或格式不正确。");
          const x = e.id ? { ...target } : { key, target: target.id, title: target.title };
          x.line = e.line;
          if (!e.id || e.metadata) {
            if (typeof e.trigger !== "string" || typeof e.subject !== "string")
              throw new Error("无法识别触发设置。");
            Object.assign(x, { desc: e.desc, trigger: e.trigger, subject: e.subject });
            if (e.metadata && meta.hosted)
              Object.assign(x, { metadata: true, damage_part: e.damage_part === true });
          }
          if (e.library) {
            x.library = e.library;
            validateLibrary(x.library,x.title);
          }
          draftSyntax(x,x.title);
          restored.set(key, x);
        }
        if (current !== pack || drafts.size) return notify("编辑内容已改变，请重新导入。");
        show("导入草稿");
        body.append(
          node(
            "p",
            data.digest === current.digest
              ? "导入后可继续编辑，点击保存才会写入。"
              : "稿次与导出时不同，请逐条核对。导入后仍需手动保存。",
          ),
        );
        for (const x of restored.values()) body.append(node("b", x.title), node("pre", x.line));
        body.append(
          btn(
            "载入 " + restored.size + " 条草稿",
            () => {
              if (current !== pack || drafts.size) return;
              modal.close();
              for (const [key, x] of restored) drafts.set(key, x);
              histories.clear();
              only = true;
              filter = $("search").value = "";
              collapsed.clear();
              select(restored.keys().next().value);
              centerSelected();
              if (small.matches) showRail(false);
            },
            "primary solid",
          ),
        );
      } catch (error) {
        notify(error.message);
      }
    };
    file.click();
  };
  function download() {
    const blob = new Blob(
      [JSON.stringify({ pack: pack.pack, digest: pack.digest, edits: [...drafts.values()] }, null, 2)],
      {
        type: "application/json",
      },
    );
    const link = node("a");
    link.href = URL.createObjectURL(blob);
    link.download = pack.pack + ".draft.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1500);
  }
  $("save").onclick = () => {
    if (!drafts.size) return;
    show("保存到卡包");
    body.append(
      node(
        "p",
        meta.hosted
          ? "上传到你的账户并保存为草稿。回到我的角色，点击发布后新房间才会加载。"
          : "将修改 " + pack.pack + ".json。原文件自动备份，重新启动对局服务后载入。",
      ),
    );
    for (const item of drafts.values()) {
      body.append(node("b", (item.id ? "修改 · " : "新增 · ") + item.title));
      const pre = node("pre");
      highlight(item.line || "未填写脚本", pre);
      if (item.library)
        body.append(
          node(
            "p",
            "配置 · " +
              Object.keys(item.library.runs || {}).length +
              " 个内部段 · " +
              Object.keys(item.library.choices || {}).length +
              " 个选单",
            "small",
          ),
        );
      body.append(pre);
    }
    const msg = node("p", "", "error"),
      actions = node("div", "", "row foot");
    const commit = btn(
      "确认保存 " + drafts.size + " 条",
      async () => {
        commit.disabled = true;
        const last = currentItem(),
          name = pack.pack;
        try {
          clearTimeout(timer);
          revision++;
          sampleVersion++;
          const result = await api("save", { edits: [...drafts.values()] });
          const focus =
            last?.id || result.entries.find((e) => e.target === last?.target && e.line === last.line)?.id;
          modal.close();
          currentPack(name, result, focus);
          notify(meta.hosted ? "已上传到账户草稿" : "卡包已保存，原文件已备份");
        } catch (e) {
          msg.textContent = e.message;
          commit.disabled = false;
        }
      },
      "primary solid",
    );
    actions.append(
      btn("导出草稿", download, "", "download"),
      node("span", "", "grow"),
      btn("取消", () => modal.close()),
      commit,
    );
    body.append(msg, actions);
  };
  $("guide").onclick = async () => {
    try {
      const data = await (await fetch(meta.hosted ? "./guide" : "/guide")).text();
      show("PLScript 编写教程");
      modal.classList.add("reading");
      let pre = false;
      for (const line of data.split("\n")) {
        if (line.startsWith("\x60\x60\x60")) {
          pre = !pre;
          continue;
        }
        if (!line.trim() || line.startsWith("# ")) continue;
        if (pre) {
          const p = node("pre");
          highlight(line, p);
          body.append(p);
          if (!line.startsWith("{"))
            body.append(
              btn(
                "复制此例",
                async (e) => {
                  const b = e.currentTarget;
                  try {
                    await navigator.clipboard.writeText(line);
                    b.textContent = "已复制";
                  } catch {
                    const r = document.createRange();
                    r.selectNodeContents(p);
                    const sel = getSelection();
                    sel.removeAllRanges();
                    sel.addRange(r);
                    b.textContent = "按 Ctrl+C 复制";
                  }
                },
                "copyExample",
                "copy",
              ),
            );
          continue;
        }
        const p = node(line.startsWith("##") ? "h2" : "p");
        line
          .replace(/^#+ /, "")
          .split("\x60")
          .forEach((s, i) => p.append(i % 2 ? node("code", s) : document.createTextNode(s)));
        body.append(p);
      }
    } catch (e) {
      notify(e.message);
    }
  };
  document.addEventListener("keydown", (e) => {
    if (modal.open) return;
    if (e.key === "Escape") {
      if (!pop.hidden) hidePop();
      else if (small.matches) showRail(false);
      return;
    }
    if (!(e.ctrlKey || e.metaKey)) return;
    if (e.key.toLowerCase() === "s") {
      e.preventDefault();
      $("save").click();
    }
    if (e.key === "Enter" && currentItem()) {
      e.preventDefault();
      simulate();
    }
    if (document.activeElement === code && ["z", "y"].includes(e.key.toLowerCase())) {
      e.preventDefault();
      rewind(e.key.toLowerCase() === "y" || e.shiftKey ? "future" : "past");
    }
  });
  window.addEventListener("beforeunload", (e) => {
    if (drafts.size) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
  function size() {
    if (meta) paint();
  }
  window.addEventListener("resize", size);
  new ResizeObserver(size).observe($("codebox"));
  api("list")
    .then((info) => {
      meta = info;
      if (meta.hosted) syncBook().catch((e) => notify(e.message));
      buildInputs();
      return openPack(meta.team);
    })
    .catch((e) => {
      notify(e.message);
      $("name").textContent = "卡包读取失败";
      $("description").textContent = e.message;
    });

  // Keep the hosted editor in this tab. The containing skill owns the draft.
  const originalUpdate = update,
    originalSelect = select;
  const localHistory = new WeakMap();
  let activeRecord = null,
    writing = false;
  function keep() {
    if (!activeRecord || !pack || !selected) return;
    localHistory.set(activeRecord, {
      h: historyState(),
      start: code.selectionStart,
      end: code.selectionEnd,
      scroll: code.scrollTop,
      original: pack.entries[0]?.line,
      at: stepIndex,
      now: code.value,
    });
  }
  update = function (...args) {
    originalUpdate(...args);
    const record = currentItem();
    if (!record) return;
    bridge.changed(record);
    activeRecord = bridge.model().row;
    keep();
    bridge.sliders();
  };
  select = function (key) {
    originalSelect(key);
    const record = currentItem();
    if (!writing && record) {
      activeRecord = bridge.model().row;
      if (record.metadata || record.library)
        bridge.changed({ ...record, library: record.library || libraryOf(record) }, true);
    }
  };
  const reset = $("reset").onclick;
  $("reset").onclick = () => {
    const previous = currentItem();
    reset();
    if ((previous?.metadata || previous?.library) && currentItem())
      bridge.changed({ ...currentItem(), library: libraryOf(currentItem()) }, true);
  };
  function bind({ row, data, info, book }) {
    if (!meta || !pack) return;
    keep();
    writing = true;
    try {
      const mem = localHistory.get(row),
        item = data.entries[0],
        same = mem && mem.now === item.line;
      meta = info;
      sharedRuns = book;
      activeRecord = row;
      if (Object.keys(fields).length !== 2 * (info.trialEffects.length + 4) + 4 ||
          info.trialEffects.some(k => !fields["target" + k])) {
        for (const key in fields) delete fields[key];
        buildInputs();
      }
      pins = [];
      currentPack(data.pack, data, item.id);
      if (same) {
        histories.set(item.id, { ...mem.h, last: 0 });
        if (mem.original !== item.line) {
          pack.entries[0] = { ...item, line: mem.original };
          drafts.set(item.id, item);
          $("reset").disabled = false;
        }
        updateHistory();
        code.setSelectionRange(mem.start, mem.end);
        stepIndex = mem.at;
        paint();
        code.scrollTop = mem.scroll;
        $("paint").scrollTop = mem.scroll;
      }
    } finally {
      writing = false;
    }
  }
  const recipe = btn("配方", () => bridge.recipe(recipe));
  recipe.dataset.do = "exampleMenu";
  const expandEditor = btn("展开", () => bridge.wide());
  $("configure").before(recipe);
  $("copy").after(expandEditor);
  const adjust = () => {
    const model = bridge.model();
    if (model.row === activeRecord && currentItem()) {
      const item = model.data.entries[0];
      Object.assign(currentItem(), {
        desc: item.desc,
        trigger: item.trigger,
        subject: item.subject,
        damage_part: item.damage_part,
      });
      $("desc").value = item.desc;
    }
  };
  const configure = $("configure").onclick;
  $("configure").onclick = () => {
    adjust();
    configure();
  };
  document.addEventListener(
    "keydown",
    (e) => {
      if (e.isComposing) return;
      const ctrl = e.ctrlKey || e.metaKey,
        key = e.key.toLowerCase();
      if (ctrl && key === "s") {
        e.preventDefault();
        e.stopImmediatePropagation();
        bridge.save();
        return;
      }
      if (ctrl && key === "k" && !modal.open) {
        e.preventDefault();
        e.stopImmediatePropagation();
        bridge.docs();
        return;
      }
      if (
        e.key === "Escape" &&
        !modal.open &&
        pop.hidden &&
        options.length === 0 &&
        expandEditor.getAttribute("aria-pressed") === "true"
      ) {
        e.preventDefault();
        e.stopImmediatePropagation();
        bridge.wide();
      }
    },
    true,
  );
  document.addEventListener("keydown", (e) => e.stopPropagation());
  document.addEventListener("input", (e) => e.stopPropagation());
  document.addEventListener("click", (e) => e.stopPropagation());
  document.addEventListener(
    "wheel",
    (e) => {
      if (!e.shiftKey || e.target !== code) return;
      e.preventDefault();
      if (!code.classList.contains("horizontal")) {
        code.classList.add("horizontal");
        $("paint").classList.add("horizontal");
        code.wrap = "off";
        paint();
      }
      code.scrollLeft += e.deltaX || e.deltaY;
      $("paint").scrollLeft = code.scrollLeft;
    },
    { passive: false },
  );
  code.addEventListener("scroll", () => {
    $("paint").scrollLeft = code.scrollLeft;
    bridge.sliders();
  });
  const wrap = btn("折行", () => {
    code.classList.remove("horizontal");
    $("paint").classList.remove("horizontal");
    code.wrap = "soft";
    code.scrollLeft = $("paint").scrollLeft = 0;
    paint();
    wrap.hidden = true;
  });
  wrap.hidden = true;
  $("copy").after(wrap);
  document.addEventListener("wheel", (e) => {
    if (e.target === code && e.shiftKey) wrap.hidden = false;
  });
  return {
    bind,
    stop() {
      keep();
      stopReplay();
      hideHints();
      hidePop();
      if (modal.open) modal.close();
    },
    play: () => simulate(),
    trialInputs: () => ({...inputs}),
    focus(i) {
      if (i != null && current[i]) focusStep(i);
      else {
        code.focus({ preventScroll: true });
        code.setSelectionRange(code.value.length, code.value.length);
      }
    },
    wide(v) {
      expandEditor.setAttribute("aria-pressed", String(v));
      expandEditor.textContent = v ? "收起" : "展开";
    },
  };
}
