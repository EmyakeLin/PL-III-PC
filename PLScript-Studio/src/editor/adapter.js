function localTrial(edit, v = {}) {
  const backup = snap(test);
  let result;
  try {
    Object.assign(test, {
      burn: v.targetBurn ?? 0,
      tremor: v.targetTremor ?? 0,
      selfBurn: v.selfBurn ?? 0,
      selfTremor: v.selfTremor ?? 0,
      hand: v.selfHandCount ?? 3,
      energy: v.selfEnergy ?? 0,
      hp: v.selfHP ?? 14,
      enemy: v.targetHP ?? 24,
      speed: v.selfSpeed ?? 3,
      otherSpeed: v.targetSpeed ?? 2,
      turn: v.turn ?? 1,
    });
    for (const f of Object.keys(effectDict()))
      for (const [t, k] of [
        ["@T", "target"],
        ["@S", "self"],
      ])
        test[t + "." + f] = v[k + f] ?? 0;
    result = trial(edit.line,edit,v);
  } finally {
    for (const k in test) if (!(k in backup)) delete test[k];
    Object.assign(test, backup);
  }
  if (!result.valid) throw Error(result.error);
  const vars = {};
  const trace = result.events.map(([command, value], pipeIndex) => {
    const x = value.match(/^(Val[\w-]*) = (.+)$/);
    if (x) vars[x[1]] = Number(x[2]);
    return { pipeIndex, command, ran: !value.includes("跳过"), values: { ...vars } };
  });
  const changes = result.rows.map(([key, b, a, to, wait]) => [
    (targets[to] || to || "自身") + " · " + key + (wait ? "（预约）" : ""),
    b,
    a,
  ]);
  return { trace, rows: changes, notes: [...result.notes, "本地试算 · 仅当前脚本，未接入对战服务。"] };
}
function localInfo() {
  updateContext();
  if (cloud) return { ...cloud.info, owner: sel.d >= 0 ? "Dice" : active() ? "Card" : "Character",
    runs: Object.keys(cloud.directory()), choices: Object.keys(pack().choices || {}) };
  const available = effectDict();
  return {
    hosted: true,
    team: String(sel.p),
    packs: Object.fromEntries(packs.map((p, i) => [i, p.name + " · 本地副本"])),
    triggers: Object.keys(T),
    subjects: Object.keys(subjects),
    words: [
      ...new Set([
        ...lib.CMDS,
        "If",
        ...Object.keys(targets),
        ...lib.ACTIONS,
        ...lib.READ,
        ...lib.STATS,
        "Stat.HandCount",
        ...Object.keys(lib.windows),
        ...Object.keys(lib.STATES).map((k) => "State." + k),
        ...Object.keys(lib.EVENTS).map((k) => "@E." + k),
        ...Object.keys(available).map((k) => "Effect." + k),
      ]),
    ],
    effects: { ...available, HandCount: "手牌数" },
    trialEffects: [...Object.keys(available).filter((k) => k !== "BindStatus"), "HandCount"],
  };
}

function inlineSnapshot() {
  const x = current(),
    address = here(),
    ep = x && !x.native ? x : entry("", defaultTime());
  const id = address,
    op = ep.raw?.operation || {};
  const item = {
    id,
    target: address,
    title: [pack().name, skillNow().name, sel.d >= 0 ? "第 " + (sel.d + 1) + " 骰" : "技能本体"].join(
      " / ",
    ),
    trigger: ep.trigger,
    subject: ep.subject,
    desc: ep.desc || "",
    line: ep.line,
    damage_part: !!ep.damage_part,
  };
  return {
    pack: sel.p + "",
    digest: "local",
    entries: [item],
    targets: [{ id: address, title: item.title }],
    libraries: { [id]: { runs: snap(op.runs || {}), choices: snap(op.choices || {}) } },
  };
}
async function localEditorRequest(url, init) {
  try {
    if (!["/api", "./api"].includes(url)) throw Error("仅本地编辑");
    const { command, edit, ...req } = JSON.parse(init.body);
    if (command === "list") return Response.json(localInfo());
    if (command === "book") return Response.json({ book: cloud ? await cloud.refreshBook() : pack().runs });
    if (command === "open") return Response.json(inlineSnapshot());
    if (cloud && ["check","run","sweep"].includes(command))
      return Response.json(await cloud.trial(command, edit, req));
    if (command === "check") {
      const error = issues({
        ...edit,
        raw: { operation: edit.library || current()?.raw?.operation },
      }).find((t) => !t.includes("只能保存在草稿里"));
      if (error) throw Error(error);
      return Response.json({ steps: segments(edit.line) });
    }
    if (command === "run") return Response.json(localTrial(edit, req.inputs));
    if (command === "sweep")
      return Response.json({
        series: req.points.map((n) => ({
          rows: localTrial(edit, { ...req.inputs, [req.axis]: n }).rows,
        })),
      });
    throw Error("请使用工作台导出本地草稿");
  } catch (err) {
    return Response.json({ error: err.message }, { status: 400 });
  }
}
