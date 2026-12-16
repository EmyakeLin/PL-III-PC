const pos = parseAddress;
function getE(addr) {
  return addr === "main" ? current() : lookupEntry(pack(), addr);
}
function toMain() {
  if (variant === "B") currentBatch();
}
function setLine(e, line) {
  e.line = line;
  helperSync(true);
  if (sel.d >= 0 && place()?.entries.includes(e)) markDie(place());
}
function editLine(line, append = false, tr = "", subject = "") {
  let e = current();
  if(e?.stack)return notify("请先切换到 PLScript，原生栈草稿会保留。");
  if (e?.native) {
    confirmDo(
      "改用 PLScript",
      "这会替换所选原生操作。原有词条可用撤销恢复。",
      () => {
        remember();
        place().entries[sel.e] = {
          ...entry(line, tr || e.trigger),
          subject: subject || e.subject,
          desc: e.desc,
          damage_part: !!e.raw?.operation?.damage_part,
          raw: typeof e.raw === "object" ? { ...e.raw, operation: {} } : undefined,
        };
        toMain();
        render(true);
      },
      "替换",
    );
    return;
  }
  remember();
  if (!e) {
    e = entry("", tr || defaultTime());
    place().entries.push(e);
    sel.e = place().entries.length - 1;
  }
  if (line || !e.line)
    setLine(
      e,
      append && e.line.trim()
        ? e.line
            .trimEnd()
            .replace(/\|\s*$/, "")
            .trimEnd() +
            " | " +
            line
        : line,
    );
  if (tr) e.trigger = tr;
  if (subject) e.subject = subject;
  markDie(place());
  closeAll();
  toMain();
  render(true);
  if (append || !e.line) focusCode();
}
function focusCode(i) {
  if (variant === "C") {
    currentEditor?.focus(i);
    return;
  }
  const field = codeInput();
  if (!field) return;
  field.focus({ preventScroll: true });
  let start = field.value.length,
    end = start;
  if (i != null) {
    let j = 0;
    for (const str of segments(field.value)) {
      const at = field.value.indexOf(str, j);
      j = at + str.length;
      if (i-- === 0) {
        start = at;
        end = j;
        break;
      }
    }
  }
  field.setSelectionRange(start, end);
  if (start === field.value.length) field.scrollLeft = field.scrollWidth;
  sync(field);
}
function sync(x) {
  const pre = x.previousElementSibling;
  if (!pre) return;
  pre.scrollLeft = x.scrollLeft;
  pre.scrollTop = x.scrollTop;
}
function defaultTime() {
  return sel.d >= 0
    ? attack(place())
      ? "on_dice_hit"
      : "on_clash_win"
    : active()
      ? "on_skill_use"
      : "on_turn_start";
}
function numEl(k) {
  const name = '[data-num="' + k + '"]';
  if (variant === "B")
    return (
      q(
        name,
        $("batchDice") ||
          q(".batchSkill.active .docBlock.isBlock") ||
          q(".batchSkill.active") ||
          document,
      ) || q(name, q(".batchSkill.active") || document)
    );
  return q(name, $("dock") || document) || q(name, q(".docBlock.isBlock") || document) || q(name);
}
function numberSet(k, value) {
  if (ProfilePolicy.isProfileField(k)) return;
  const n = numEl(k);
  if (!n) return;
  const v = clamp(
    k === "multiplier" || k.startsWith("at") ? Math.round(value * 1000) / 1000 : Math.round(value),
    +n.dataset.min,
    +n.dataset.max,
  );
  if (!Number.isFinite(v) || +n.textContent === v) return;
  if (k.startsWith("test.")) {
    test[k.slice(5)] = v;
    refreshTrial(false);
    return;
  }
  remember("val." + k);

  if (["base_value", "multiplier", "final_bonus"].includes(k)) {
    let d = place();
    if (v === (k === "multiplier" ? 1 : 0)) delete d[k];
    else d[k] = v;
    markDie(d);
    refreshDice();
    return;
  }
  if (k.startsWith("part") || k === "ceiling") {
    const d = place();
    if (k === "ceiling") {
      if (v === sides[d.level - 1]) delete d.roll_max;
      else d.roll_max = v;
    } else {
      const j = Number(k.slice(4));
      const part = d.parts[j] ?? { kind: "物理", at: 0 };
      part.n = v;
      savePart(part);
      d.parts[j] = part;
    }
    markDie(d);
    refreshDice();
    return;
  }
  if (k.startsWith("literal")) {
    changeConstant(Number(k.slice(7)), v);
    return;
  }
  if (k === "cost") {
    skillNow().cost = v;
    const cost = q('#railList [data-do="skill:' + sel.k + '"] .caption');
    if (cost && !skillNow().out_of_combat) cost.textContent = v + " 费";
  }
  displayNumber(k, v);
}
