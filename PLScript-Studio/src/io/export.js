function program(m) {
  return {
    op: "program",
    code: [
      "$player.cardspace.hand.content",
      "SIZE",
      Number(m[4]),
      ...{ ">=": ["GE"], ">": ["GT"], "<=": ["LE"], "<": ["LT"], "==": ["EQ"], "!=": ["EQ", "NOT"] }[
        m[3]
      ],
      ["$self", effects[m[1]] || m[1], Number(m[2]), "STATUS"],
      "WHEN",
    ],
  };
}
function explain() {
  let m = current()?.line.trim().match(handPattern) || handLine.match(handPattern);
  sheet(
    "手牌与能源",
    note(
      "外层词条选择「回合开始时」，主体选择「持有者」。@S-P 是己方玩家，@S 是获得能源的角色。手牌数包括己方的全部手牌。",
    ) +
      textBlock(m[0]) +
      note(
        "Stat.HandCount 和 Effect.Energy 是本地样稿扩展。现有解析器无法直接执行这行。匹配此写法时，导出会把整条操作转成下面的原生栈程序。",
      ) +
      textBlock(JSON.stringify({ trigger: "on_turn_start", operation: program(m) }, null, 2)) +
      btn("copyData", "复制原生词条", "outline"),
    null,
    "",
    "big",
  );
}
function toGame(p = pack()) {
  if (!p.actors.length) throw Error("请先创建角色");
  if ([p.team, ...p.actors.flatMap((a) => a.pages)].some((s) => !s.name.trim()))
    throw Error("有未命名的技能或被动。");
  function local(line) {
    if (line.includes("Stat.HandCount"))
      throw Error("此手牌数表达式无法自动转换。请使用手牌配方，或导出可编辑草稿。");
    return line.replace(/Effect\.Energy\b/g, "Effect.能源");
  }
  function spec(e) {
    if(e.stack)return withEntryFields(e, stackSpec(e));
    if (e.native) {
      if (
        typeof e.raw === "string" ||
        (e.desc === (e.raw.description || "原生词条") &&
          e.trigger === e.raw.trigger &&
          e.subject === (e.raw.subject || "owner"))
      )
        return e.raw;
      return { ...e.raw, description: e.desc, trigger: e.trigger, subject: e.subject };
    }
    if (!e.line.trim()) {
      const row = allRows().find((x) => x.e === e);
      throw Error((row ? row.path + " · " : "") + "有空白词条，请写入命令或删除空词条");
    }
    if (
      segments(e.line).length > ScriptLimits.steps ||
      e.line.length > ScriptLimits.length ||
      /[\r\n]/.test(e.line)
    )
      throw Error(
        "脚本需为单行，不超过 " + ScriptLimits.length + " 字符和 " + ScriptLimits.steps + " 节。",
      );
    const raw = e.raw || {},
      m = e.line.trim().match(handPattern);
    if (
      raw.operation?.plscript === e.line &&
      e.trigger === raw.trigger &&
      e.subject === (raw.subject || "owner") &&
      e.desc === (raw.description || "") &&
      e.damage_part === !!raw.operation.damage_part &&
      !/Run |Choose /.test(e.line)
    )
      return raw;
    let operation;
    if (m) operation = program(m);
    else {
      operation = snap({ ...raw.operation, plscript: local(e.line) });
      if (e.damage_part) operation.damage_part = true;
      else delete operation.damage_part;
      const runs = { ...p.runs, ...raw.operation?.runs },
        choices = { ...p.choices, ...raw.operation?.choices },
        used = new Set();
      function prepare(src) {
        for (const x of src.matchAll(/(?:^|\|)\s*(Run|Choose) ([\w.-]+)/g)) {
          let [_, kind, k] = x,
            group = kind === "Run" ? "runs" : "choices",
            v = (kind === "Run" ? runs : choices)[k];
          if (!v || typeof v === "function") throw Error("请先定义 " + kind + " " + k);
          if (used.has(group + k)) continue;
          used.add(group + k);
          (operation[group] ??= {})[k] = kind === "Run" ? local(v) : snap(v);
          if (kind === "Run") prepare(v);
        }
      }
      prepare(e.line);
    }
    return withEntryFields(e, {operation, ...(e.stackText ? {studio_other:e.stackText} : {})});
  }
  function page({ draft, passive, range, dice, entries, omitEntries, ...rest }) {
    let out = { ...rest, entries: entries.map(spec) };
    if (omitEntries && !entries.length) delete out.entries;
    if (!passive) {
      if (range || rest.range_level !== undefined) out.range_level = range;
      out.dice = dice.map(({ entries, parts, printPrevious, ...d }) => ({
        ...d,
        entries: printedEntries({ entries, parts }, spec),
      }));
    }
    return out;
  }
  return {
    faction: p.name,
    status_rules: p.status_rules,
    status_entries: p.status_entries,
    faction_passives: [page(p.team)],
    characters: p.actors.map(({ rank, hp, pages, sprite, ...a }) => ({
      ...a,
      faction: p.name,
      rank: rankIds[rank],
      max_hp: hp,
      ...(sprite ? { sprite_svg: a.id + ".svg" } : {}),
      passive_skills: pages.filter((x) => x.passive).map(page),
      skills: pages.filter((x) => !x.passive).map(page),
    })),
  };
}
function zip(files) {
  const bytes = new TextEncoder(),
    blocks = [],
    directory = [];
  let offset = 0,
    total = 0;
  const u = (n) => new Uint8Array([n & 255, (n >>> 8) & 255]),
    l = (n) => new Uint8Array([n & 255, (n >>> 8) & 255, (n >>> 16) & 255, (n >>> 24) & 255]);
  for (let [name, txt] of files) {
    let n = bytes.encode(name),
      b = bytes.encode(txt),
      crc = -1;
    for (let c of b) {
      crc ^= c;
      for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
    }
    let info = [u(20), u(2048), u(0), u(0), u(33), l(~crc), l(b.length), l(b.length), u(n.length), u(0)];
    blocks.push(l(0x04034b50), ...info, n, b);
    directory.push(l(0x02014b50), u(20), ...info, u(0), u(0), u(0), l(0), l(offset), n);
    offset += 30 + n.length + b.length;
    total += 46 + n.length;
  }
  return new Blob(
    [
      ...blocks,
      ...directory,
      l(0x06054b50),
      u(0),
      u(0),
      u(files.length),
      u(files.length),
      l(total),
      l(offset),
      u(0),
    ],
    { type: "application/zip" },
  );
}
function download(name, b) {
  let a = document.createElement("a");
  a.download = name;
  a.href = URL.createObjectURL(typeof b === "string" ? new Blob([b], { type: "application/json" }) : b);
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4500);
}
function gameExport() {
  let data;
  try {
    data = JSON.stringify(toGame(), null, 2);
  } catch (err) {
    sheet("暂时无法导出游戏卡包", note(err.message) + btn("draft", "导出可编辑草稿", "outline"));
    return;
  }
  const p = pack(),
    sprites = p.actors.filter((x) => x.sprite).map((a) => ["sprites/" + a.id + ".svg", a.sprite.data]),
    base = p.sample ? "waa_cang_feng" : "plscript_" + p.actors[0].id;
  sheet(
    "导出本地游戏卡包",
    (p.sample
      ? note(
          "这是藏锋事务所的编辑副本，保留原角色 ID 和状态名。只在隔离的测试目录替换同名文件，不能和原包同时加载。",
        )
      : "") +
      note("导出会转换手牌与能源配方。任意改写的脚本仍需在本地游戏中验证。此文件不用于社区上传。") +
      note(
        sprites.length ? "含角色 SVG，将打包为 ZIP，保留 sprites 目录。" : "不含角色 SVG，导出 JSON。",
      ),
    () => {
      if (sprites.length) download(base + ".zip", zip([[base + ".json", data], ...sprites]));
      else download(base + ".json", data);
    },
    "下载",
  );
}
