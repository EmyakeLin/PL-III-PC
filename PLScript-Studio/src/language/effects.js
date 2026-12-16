const {
  effectDict,
  updateContext,
  effectRecord,
  pickResults,
  suggestWords,
  matchingText,
  scoreEffect,
  foldTerm,
} = (() => {
  const commonTitles = new Set(
    "光点碎裂 威压 强壮 虚弱 迅捷 束缚 骰子等级提升 骰子等级降低 限制 凝聚 烧伤 爆燃 裂血 呼吸 失衡 致命失衡 能源".split(
      " ",
    ),
  );
  const extraTitles = [
    "暗笼",
    "暗涌",
    "拔芯",
    "崩解",
    "崩离",
    "崩裂",
    "崩析",
    "残雪·幽蓝流光·活化",
    "充能",
    "纯能",
    "弹药",
    "电叉·回环舞·活化",
    "电叉·极锐刺·活化",
    "电击",
    "电流",
    "光涌",
    "黑白共舞",
    "环境同调",
    "环境压制",
    "灰界",
    "毁灭模式",
    "剑壳外置",
    "剑壳镇压",
    "剑芯过热",
    "裂伤",
    "裂伤拘束",
    "领域洞悉",
    "炉温",
    "麻痹",
    "弥合",
    "铭刻",
    "能源封印",
    "偏转力场",
    "破甲",
    "全开",
    "深秋·风卷残叶·活化",
    "溯源标记",
    "隧道",
    "隧道开启",
    "骰级免疫",
    "涡流",
    "星结",
    "羽流·反制",
    "羽流·林秋",
    "羽流·势",
    "羽流·延攻",
    "羽流·制衡",
    "羽流·终",
    "羽流·终（Emyake）",
    "载体·堆芯熔毁",
    "载体·伤害提升",
    "载体·威压",
    "战甲",
    "折影",
    "折影化铭刻",
    "折影化铭刻（Emyake）",
  ];
  const englishNames = {
    威压: "pressure intimidation",
    骰子等级提升: "dice level up",
    骰子等级降低: "dice level down",
    凝聚: "focus cohesion",
    光点碎裂: "light shatter",
    裂血: "blood rupture bleed",
    呼吸: "breathing breath",
    充能: "charge",
    纯能: "pure energy",
    弹药: "ammo",
    麻痹: "paralysis",
    战甲: "armor",
    隧道: "tunnel",
    能源封印: "energy seal",
    光涌: "light surge",
    暗涌: "dark surge",
    虚弱: "weak",
    爆燃: "blast",
    烧伤: "burn",
    失衡: "stagger",
    剑芯过热: "overheat",
    电击: "shock",
    电流: "current",
    强壮: "power",
    涡流: "vortex",
    受伤: "wounded",
  };
  const fxTable = new Map(),
    fxByLabel = new Map();
  let activeFx = new Set(),
    scopeActor = null,
    scopePack = null,
    scopeTitle = "";
  const foldTerm = (s) =>
    String(s ?? "")
      .toLowerCase()
      .normalize("NFKC")
      .replace(/[\s._·\-:（）()]/g, "");
  function termsFor(key, title, extra = "") {
    const syllables = globalThis.pinyinPro
      .pinyin(title, { toneType: "none", type: "array", nonZh: "removed" })
      .map((x) => x.toLowerCase().replace(/ü/g, "v"));
    return [key, title, extra, syllables.join(""), syllables.map((s) => s[0]).join("")]
      .map(foldTerm)
      .filter(Boolean);
  }
  function registerEffects() {
    fxTable.clear();
    fxByLabel.clear();
    function register(k, title, extra = "") {
      if (fxTable.has(k)) return;
      const data = {
        key: k,
        title,
        terms: termsFor(k, title, (englishNames[title] || "") + " " + extra),
      };
      fxTable.set(k, data);
      fxByLabel.set(title, data);
    }
    for (const [key, label] of Object.entries(lib.EFFECTS))
      if (key !== "BindStatus") register(key, label);
    if (!cloud) register("Energy", "能源");
    for (const label of cloud ? statusKeys() : [...commonTitles, ...extraTitles, ...statusKeys()]) {
      if (fxByLabel.has(label)) continue;
      const spec = pack().status_rules[label] || {};
      register(
        label,
        label,
        [
          spec.name_en,
          spec.english_name,
          spec.alias,
          ...(Array.isArray(spec.aliases) ? spec.aliases : []),
        ]
          .filter(Boolean)
          .join(" "),
      );
    }
    if (fxByLabel.has("束缚")) fxByLabel.get("束缚").terms.push("bindstatus");
    scopePack = pack();
    scopeTitle = statusKeys().join("\u001f");
  }
  function validEffectKey(k) {
    if (cloud) return Object.hasOwn(lib.EFFECTS, k) || Object.hasOwn(pack().status_rules, k);
    return (
      Object.hasOwn(lib.EFFECTS, k) ||
      k === "Energy" ||
      (/^[\p{L}_][\p{L}\p{N}_]*$/u.test(k) && /[^\x00-\x7f]/.test(k))
    );
  }
  function effectDict() {
    const all = { ...(cloud ? lib.EFFECTS : effects) };
    for (const [k, x] of fxTable) if (validEffectKey(k)) all[k] = x.title;
    return all;
  }
  function updateContext(refresh = false) {
    const signature = statusKeys().join("\u001f"),
      p = pack(),
      who = faction() ? skillNow() : actor();
    if (p !== scopePack || signature !== scopeTitle) {
      registerEffects();
      refresh = true;
    }
    if (!refresh && scopeActor === who) return;
    scopeActor = who;
    const seen = new Set(),
      included = new Set(commonTitles);
    const visit = (v) => {
      if (typeof v === "string") {
        for (const m of v.matchAll(/Effect\.([\p{L}_][\p{L}\p{N}_]*)/gu))
          included.add(fxTable.get(m[1])?.title || m[1]);
        if (fxByLabel.has(v)) included.add(v);
        for (const m of v.matchAll(/(?:^|\|)\s*(Run|Choose)\s+([\w.-]+)/g)) {
          const id = m[1] + m[2];
          if (seen.has(id)) continue;
          seen.add(id);
          visit((m[1] === "Run" ? p.runs : p.choices)[m[2]]);
        }
      } else if (v && typeof v === "object") {
        for (const [k, x] of Object.entries(v)) {
          if (["sprite", "icon_svg", "svg", "image", "portrait"].includes(k)) continue;
          if (fxByLabel.has(k)) included.add(k);
          if (["description", "desc", "printed_text"].includes(k) && typeof x === "string")
            for (const title of fxByLabel.keys())
              if (title.length > 1 && x.includes(title)) included.add(title);
          visit(x);
        }
      }
    };
    visit(who.pages || who);
    for (const name of included) {
      if (seen.has("status:" + name)) continue;
      seen.add("status:" + name);
      visit(p.effects?.find(page=>page.name===name)?.entries ?? p.status_entries[name]);
    }
    activeFx = included;
  }
  function effectRecord(text) {
    const key = String(text).replace(/^Effect\./i, "");
    return (
      fxTable.get(key) || fxByLabel.get(key) || (key === "BindStatus" ? fxTable.get("Bind") : undefined)
    );
  }
  function scoreEffect(info, query) {
    if (!info) return 99;
    if (!query) return activeFx.has(info.title) ? 1 : 99;
    if (info.terms.includes(query)) return 0;
    if (info.terms.some((s) => s.startsWith(query))) return 1;
    return info.terms.some((s) => s.includes(query)) ? 2 : 99;
  }
  function pickResults(items, raw) {
    updateContext();
    const q = foldTerm(raw),
      needle = foldTerm(raw.replace(/^effect\./i, "").replace(/^(目标|自身)/, ""));
    const results = [];
    for (const item of items) {
      const [k, label, hint] = item,
        match = /^(target|self)(.+)$/.exec(k);
      const info = k.startsWith("Effect.") ? effectRecord(k) : match ? effectRecord(match[2]) : null;
      if (info && k.endsWith("BindStatus") && !q) continue;
      const direct = foldTerm([k, label, hint].join(" "));
      const quality = info ? scoreEffect(info, needle) : 99;
      if (!cloud && info && quality === 99 && !needle) continue;
      if (q && !direct.includes(q) && quality === 99) continue;
      if (/^(目标|自身)/.test(raw) && !label.startsWith(raw.slice(0, 2))) continue;
      results.push([item, needle ? Math.min(quality, direct.startsWith(q) ? 1 : 3) : info && quality === 99 ? 1 : 0]);
    }
    return results.sort((a, b) => a[1] - b[1]).map((x) => x[0]);
  }
  function suggestWords(words, prefix) {
    updateContext();
    const fx = /^Effect\./i.test(prefix),
      input = prefix.toLowerCase(),
      search = foldTerm(prefix.replace(/^effect\./i, ""));
    const out = [];
    for (const word of new Set(words)) {
      if (word === prefix) continue;
      if (!word.startsWith("Effect.")) {
        if (!fx && word.toLowerCase().startsWith(input)) out.push([word, 0]);
        continue;
      }
      if (word === "Effect.BindStatus" && !search) continue;
      const info = effectRecord(word),
        rank = cloud && info && !search && !activeFx.has(info.title) ? 3 : scoreEffect(info, search);
      if (rank < 99) out.push([word, rank + (fx ? 0 : 1)]);
    }
    return out
      .sort((a, b) => a[1] - b[1])
      .slice(0, 40)
      .map((a) => a[0]);
  }
  function matchingText(text, word) {
    const key = foldTerm(word);
    if (!key || foldTerm(text).includes(key)) return true;
    for (const m of String(text).matchAll(/Effect\.([\p{L}_][\p{L}\p{N}_]*)/gu))
      if (scoreEffect(effectRecord(m[1]), key) < 99) return true;
    return false;
  }

  return {
    effectDict,
    updateContext,
    effectRecord,
    pickResults,
    suggestWords,
    matchingText,
    scoreEffect,
    foldTerm,
  };
})();
function filterStatuses() {
  const query = foldTerm($("findEffects")?.value);
  updateContext();
  const container = $("statusList");
  if (!container) return;
  const list = statusKeys()
    .map((key, i) => [key, i, scoreEffect(effectRecord(key), query)])
    .filter(([, i, rank]) => rank < 99)
    .sort((a, b) => a[2] - b[2]);
  container.innerHTML =
    list
      .map(
        ([n, i]) =>
          '<div class="statusBox">' +
          btn(
            "status:" + i,
            "<b>" +
              esc(n) +
              '</b><span class="grow"></span>' +
              (pack().status_rules[n]?.icon_svg ? '<span class="caption">SVG</span>' : "") +
              ic("right"),
            "item",
          ) +
          note(pack().status_rules[n]?.description || "") +
          "</div>",
      )
      .join("") ||
    note(query ? "没有匹配的卡包状态。" : "当前角色没有引用自定义状态，输入关键词可搜索整个卡包。");
  icons(container);
}
updateContext(true);
