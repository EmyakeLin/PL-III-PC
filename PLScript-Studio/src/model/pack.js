const hash = () => Math.random().toString(36).slice(2, 10);
const entry = (line, trigger = "on_dice_hit") => ({
  line,
  trigger,
  subject: "owner",
  desc: "",
  damage_part: false,
});
const die = (type = "slash", level = 3, line = "") => ({
  type,
  level,
  parts: [],
  entries: line ? [entry(line)] : [],
});
function skill(i, name, code = "") {
  return {
    id: hash(),
    name: name || "技能 " + i,
    cost: i % 4 || 1,
    range: 0,
    entries: [],
    dice: [die("slash", 3, code)],
  };
}

const passive = (name = "角色被动", entries = []) => ({ name, entries, dice: [], passive: true });
function char(name, title = "", rank = 0) {
  return {
    name,
    title,
    rank,
    id: "pls_" + hash(),
    hp: 9,
    pages: [passive(), ...Array.from({ length: sizes[rank] }, (_, j) => skill(j + 1))],
  };
}
function makePack(name) {
  return {
    name,
    team: passive("阵营被动"),
    actors: [],
    status_rules: {},
    status_entries: {},
    runs: {},
    choices: {},
  };
}
Object.assign(T, {
  "BEFORE APPLY_DAMAGE": "承受伤害前",
  "AFTER CHECK_DEATH": "死亡检查后",
  on_dice_use: "掷骰时",
  on_skill_replaced: "技能被替换时",
  "BEFORE DESTROY": "摧毁前",
  "AFTER PAY_COST": "支付费用后",
  "AFTER APPLY_DAMAGE": "承受伤害后",
  before_attack_target: "选择攻击目标前",
  before_one_sided_attack: "单方面攻击前",
  "AFTER SPEND_STATUS": "消耗状态后",
  "BEFORE DAMAGE": "造成伤害前",
  on_pre_reveal_play: "开牌前出牌时",
});

const grades = ["物理", "穿甲", "超穿甲", "光点", "真实"];
const attacks = ["slash", "pierce", "blunt"];
const attack = (d) => attacks.includes(d?.type);
// A printed value is a native string. Marked programs remain programs, even
// when their source happens to look like the old generated damage template.
function parsePrinted(value) {
  if (typeof value !== "string") return;
  const s = value.trim();
  const m = s.match(/^(群体\s*)?(\d+)\s*(?:点\s*)?(超穿甲|穿甲|普通|物理)?(?:直伤|伤害)?$/) ||
            s.match(/^()(\d+)\s*(?:点\s*)?(光点|真实)(?:伤害)?$/);
  if (!m) return;
  return { n: Number(m[2]), kind: !m[3] || m[3] === "普通" ? "物理" : m[3], aoe: !!m[1] };
}
function printedValue(part) {
  const old = parsePrinted(part.original);
  if (old && old.n === part.n && old.kind === part.kind && old.aoe === !!part.aoe) return part.original;
  if (!Number.isSafeInteger(part.n) || part.n < 0 || !grades.includes(part.kind) ||
      (part.aoe && grades.indexOf(part.kind) > 2)) throw Error("请检查印刷伤害的数值、等级和群体范围。");
  return (part.aoe ? "群体 " : "") + part.n + (part.kind === "物理" ? "" : " " + part.kind);
}
function splitDamage(d) {
  // Draft v1 stored some marked scripts inside parts. Put them back in
  // their exact authored positions without interpreting or rewriting them.
  const all = [...d.entries];
  for (const part of [...(d.parts || [])].reverse()) {
    const item = part.script || fromSpec(printedValue(part));
    all.splice(clamp(part.at, 0, d.entries.length), 0, item);
  }
  d.entries = [];
  d.parts = [];
  for (const e of all) {
    const part = e.native && parsePrinted(e.raw);
    if (part) d.parts.push({ ...part, at: d.entries.length, original: e.raw });
    else d.entries.push(e);
  }
  return d;
}
function movePrintedPart(d, index, position) {
  const ordered = d.entries.map(() => null);
  for (const part of [...d.parts].reverse()) ordered.splice(part.at, 0, part);
  const chosen = d.parts[index];
  ordered.splice(ordered.indexOf(chosen), 1);
  ordered.splice(position, 0, chosen);
  d.parts = [];
  let at = 0;
  for (const part of ordered) {
    if (part === null) at++;
    else { part.at = at; d.parts.push(part); }
  }
}
function printedEntries(d, compile) {
  const output = d.entries.map(compile);
  for (const item of [...(d.parts || [])].reverse()) {
    const key = clamp(item.at, 0, d.entries.length);
    output.splice(key, 0, item.script ? compile(item.script) : printedValue(item));
  }
  return output;
}
// Preserve the optionality of source fields and never conflate a display
// object on the entry with the execution flag on its active operation.
function withEntryFields(e, body) {
  const { studio_other, operation, ...outer } = typeof e.raw === "object" && e.raw || {};
  const row = { ...outer, ...body, trigger:e.trigger };
  if (!e.raw || Object.hasOwn(outer,"subject") || e.subject !== "owner") row.subject = e.subject;
  if (!e.raw || Object.hasOwn(outer,"description") || e.desc) row.description = e.desc;
  if (e.damage_part || Object.hasOwn(operation || {}, "damage_part"))
    row.operation.damage_part = !!e.damage_part;
  else delete row.operation.damage_part;
  return row;
}
function pageFields(s) {
  const { draft, passive, range, dice, entries, omitEntries, ...rest } = s;
  return rest;
}
function dieFields(d) {
  const { entries, parts, printPrevious, ...rest } = d;
  return rest;
}
function fromSpec(raw) {
  const stack=stackBuffer(raw);
  if(stack)return stack;
  let line = raw?.operation?.plscript;
  if (typeof line !== "string")
    return {
      native: true,
      raw,
      trigger: raw?.trigger || "on_dice_hit",
      subject: raw?.subject || "owner",
      desc: typeof raw === "string" ? raw : raw.description || "原生词条",
      line: "",
    };
  return {
    raw,
    trigger: raw.trigger,
    subject: raw.subject || "owner",
    desc: raw.description || "",
    line,
    damage_part: !!raw.operation.damage_part,
    ...(cloud && raw.studio_other ? {stackText:raw.studio_other} : {}),
  };
}
function fromSkill(raw, p) {
  const { entries = [], dice = [], ...rest } = raw;
  return {
    ...rest,
    omitEntries: !Object.hasOwn(raw, "entries"),
    range: rest.range_level ?? 0,
    passive: p,
    entries: entries.map(fromSpec),
    dice: dice.map(({ entries = [], ...d }) => splitDamage({ ...d, entries: entries.map(fromSpec) })),
  };
}
function sample() {
  const p = makePack(localPack.faction);
  p.sample = true;
  p.status_rules = snap(localPack.status_rules);
  p.status_entries = snap(localPack.status_entries);
  p.team = fromSkill(localPack.faction_passives[0], true);
  p.actors = localPack.characters.map(({ passive_skills, skills, max_hp, rank, ...rest }) => ({
    ...rest,
    hp: max_hp,
    rank: rankIds.indexOf(rank),
    pages: [...passive_skills.map((s) => fromSkill(s, true)), ...skills.map((s) => fromSkill(s, false))],
  }));
  p.actors[0].pages.unshift({
    ...passive("手牌与能源", [
      { ...entry(handLine, "on_turn_start"), desc: "若己方手牌数不低于 3 张，自身获得 1 层能源。" },
    ]),
    draft: true,
  });
  return p;
}
