// Both text editors and the token menu consume the declarations of the staged engine.
// This is completion only. The native binder remains authoritative for dynamic types.
function authoringOptions(meta, text, start, end, library = {}) {
  const d = meta.discovery;
  if (!d) return null;
  const mask = (s) => s.replace(/"(?:[^"\\]|\\.)*"/g, '""');
  const before = mask(text.slice(0, start));
  if (before.replaceAll('""', "").includes('"')) return [];
  const steps = scriptPipes(before);
  const left = steps.pop().trimStart();
  const after = scriptPipes(mask(text.slice(end)))[0];
  const token = text.slice(start, end);
  const effects = () => Object.keys(meta.effects).map((k) => "Effect." + k);
  const headers = left.match(/^(On|Before|After)\s+$/);
  if (headers)
    return Object.keys(d.headers).filter((h) => h.startsWith(headers[1] + " "))
      .map((h) => h.slice(headers[1].length + 1) + ":");
  if (/^Run\s+$/.test(left)) return [...new Set([...(meta.runs || []), ...Object.keys(library.runs || {})])];
  if (/^Choose\s+$/.test(left)) return [...new Set([...(meta.choices || []), ...Object.keys(library.choices || {})])];
  if (/^Operate\s+$/.test(left)) return Object.keys(d.actions);
  const action = left.match(/^Operate\s+(\w+)\s+(.*)$/);
  const declaration = action && Object.hasOwn(d.actions, action[1]) && d.actions[action[1]];
  if (declaration && !/->|\bIf\b/.test(action[2])) {
    const parts = action[2].split(",");
    const param = declaration.inputs[parts.length - 1];
    if (!parts.at(-1).trim() && param) {
      if (param.domain === "effect") return effects();
      if (param.values.length) return param.values;
    }
  }
  const roots = { ...d.roots, "@O": meta.owner };
  const names = { ...roots };
  const groups = Object.keys(d.groups);
  let receipt;
  for (const line of steps) {
    const s = line.trim();
    // Propagate only unambiguous assignments. Never run user code to discover a type.
    const get = s.match(/^Get\s+(\S+)\s+Status\.([\w-]+)\b/);
    const op = s.match(/^Operate\s+(\w+)\b/);
    const log = s.match(/^Log(?:\s+(?:->\s*)?(\S+))?$/);
    const set = s.match(/^Set\s+(\S+)\s*=\s*(\S+)$/);
    if (get || log) {
      const kind = log ? receipt : d.fields[names[get[1]]]?.[get[2]]?.result;
      const dest = (log ? log[1] : s.match(/->\s*(\S+)$/)?.[1]) || d.slots[kind];
      if (kind && dest) names[dest] = kind;
    } else if (set) names[set[1]] = names[set[2]];
    receipt = op && d.actions[op[1]]?.result;
  }
  const objects = Object.keys(names).filter((k) => Object.hasOwn(d.fields, names[k]));
  if (/\bCredit\s+$/.test(left)) return ["@D"];
  if (/^Apply\s+.+->\s*$/.test(left))
    return [...objects.filter((key) => names[key] === d.roots["@S"]), ...groups];
  if (declaration && /->\s*$/.test(left)) {
    const accepts = (k) => declaration.receivers.includes(names[k]);
    return [...objects.filter(accepts), ...(declaration.receivers.includes(d.roots["@S"]) ? groups : [])];
  }
  if (/^Set\s+Status\.\S+\s+=.+->\s*$/.test(left))
    return objects.filter((k) => d.storage.includes(names[k]));
  const get = left.match(/^Get\s+(\S+)\s+$/);
  const set = /^Set\s+$/.test(left);
  if (get || (set && (!token || /^S/i.test(token)))) {
    const key = get ? get[1] : after.match(/->\s*(\S+)/)?.[1];
    const group = groups.includes(key);
    const kind = group ? d.roots["@S"] : names[key];
    const fields = get ? Object.keys(d.fields[kind] || {}).map((k) => "Status." + k) : [];
    if ((set && !key) || d.storage.includes(kind)) {
      const slots = new Set(Object.values(d.slots).filter(Boolean));
      const records = mask(text).match(/\bStatus\.(?:Val|Inst|List|Bool)(?:\d+|-[a-zA-Z]\w*)/g) || [];
      fields.push(...records, ...Array.from(slots, (slot) => "Status." + slot + "-Record"));
    }
    if (group) fields.push(...d.groups[key]);
    if (get && Object.hasOwn(d.selectors, key)) fields.push(...d.selectors[key]);
    if (get && kind === d.roots["@S"]) fields.push(...effects());
    return [...new Set(fields)];
  }
  if (token.startsWith("Effect.") || /^Apply\s+$/.test(left)) return effects();
  if (token.startsWith("@") || /^Get\s+$/.test(left)) return [...objects, ...groups];
  return null;
}
let hints = [],
  hintIndex = 0,
  hintTarget = null;
function hideHints() {
  const h = $("hints");
  if (h) {
    h.hidden = true;
    h.innerHTML = "";
  }
  if (hintTarget) hintTarget.removeAttribute("aria-activedescendant");
  hintTarget = null;
  hints = [];
}
function complete(x, forced = false) {
  hideHints();
  if (x.selectionStart !== x.selectionEnd) return;
  let left = x.value.slice(0, x.selectionStart),
    token = left.match(/[@\w.\p{L}:-]+$/u)?.[0] || "",
    native = cloud && authoringOptions(localInfo(), x.value, left.length - token.length, left.length,
      current()?.raw?.operation);
  if (!forced && !token) return;
  const match = /\bOperate\s+[\w.]*$/i.test(left),
    call = left.match(/\b(Run|Choose)\s+[\w.]*$/);
  let items = call
    ? Object.keys(call[1] === "Run" ? (cloud ? cloud.directory() : pack().runs) : pack().choices)
    : match
      ? lib.ACTIONS
      : cloud ? cloud.info.words : [
          ...lib.CMDS,
          "If",
          ...Object.keys(targets),
          ...Object.keys(effects).map((f) => "Effect." + f),
          ...lib.READ,
          ...lib.STATS,
          "Stat.HandCount",
          ...statusKeys().map((k) => "Effect." + k),
          ...Object.keys(lib.STATES).map((k) => "State." + k),
          ...Object.keys(lib.EVENTS).map((k) => "@E." + k),
          ...Object.keys(lib.windows),
          "Val",
          "Bool",
          "List",
          "Inst",
          ...(x.value.match(/\b(?:Val|Bool|Inst|List)[\w-]*/g) || []),
        ];
  hints = suggestWords(native || [...items, ...Object.keys(effectDict()).map((k) => "Effect." + k)], token).slice(
    0,
    32,
  );
  if (!hints.length) return;
  hintTarget = x;
  hintIndex = 0;
  const h = $("hints"),
    r = x.getBoundingClientRect();
  h.hidden = false;
  h.innerHTML = hints
    .map((v, i) =>
      btn(
        "hint:" + i,
        "<u>" +
          esc(v) +
          "</u><span>" +
          esc(v.startsWith("Effect.") ? effectRecord(v)?.title || "" : targets[v] || acts[v] || "") +
          "</span>",
        "item",
        "",
        'role="option" id="option' + i + '"',
      ),
    )
    .join("");
  h.style.left = clamp(r.left, 6, innerWidth - h.offsetWidth - 6) + "px";
  h.style.top =
    clamp(
      r.bottom + 6 + h.offsetHeight < innerHeight ? r.bottom + 6 : r.top - h.offsetHeight - 6,
      6,
      innerHeight - h.offsetHeight - 6,
    ) + "px";
  highlightHint(0);
}
function highlightHint(i) {
  if (!hintTarget) return;
  hintIndex = (i + hints.length) % hints.length;
  qa("#hints button").forEach((b, j) => {
    b.classList.toggle("pick", j === hintIndex);
    b.setAttribute("aria-selected", j === hintIndex);
  });
  const b = $("option" + hintIndex);
  hintTarget.setAttribute("aria-activedescendant", b.id);
  b.scrollIntoView({ block: "nearest" });
}
function applyHint(i) {
  const x = hintTarget;
  if (!x) return;
  const l = x.selectionStart,
    key = x.value.slice(0, l).match(/[@\w.\p{L}:-]+$/u)?.[0] || "",
    r = x.value.slice(l).match(/^[\w.:-]+/)?.[0] || "";
  writeCode(x, hints[i], l - key.length, l + r.length);
}
