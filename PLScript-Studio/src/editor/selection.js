function startRule(t, focus = true) {
  if (current()) {
    if (current().trigger === t) return;
    change(() => {
      current().trigger = t;
      markDie(place());
    }, true);
  } else {
    remember();
    newRule(t);
    render(true);
    if (focus) focusCode();
  }
}
function addRule() {
  if (current() && !current().native && !current().line && !current().desc) {
    focusCode();
    return;
  }
  remember();
  newRule(defaultTime());
  render(true);
  focusCode();
}
function updatePartsAfterRemoval(d, j) {
  for (const part of d.parts || []) if (part.at > j) part.at--;
  markDie(d);
}
function damageTextOf(e) {
  return e?.raw?.damage_part?.text || e?.desc || "";
}
function editorLocation() {
  const field = document.activeElement;
  if (!field?.matches("[data-code],[data-desc]")) return;
  return {
    code: field.dataset.code,
    desc: field.dataset.desc,
    index: field.selectionStart,
    end: field.selectionEnd,
    x: field.scrollLeft,
    y: field.scrollTop,
    at: [sel.p, sel.a, sel.k, sel.d, sel.e].join("/"),
  };
}
function restoreEditor(mem) {
  if (!mem || mem.at !== [sel.p, sel.a, sel.k, sel.d, sel.e].join("/")) return;
  const field = q(mem.code ? '[data-code="' + mem.code + '"]' : '[data-desc="' + mem.desc + '"]');
  if (!field) return;
  field.focus({ preventScroll: true });
  field.setSelectionRange(mem.index, mem.end);
  field.scrollLeft = mem.x;
  field.scrollTop = mem.y;
  if (mem.code) sync(field);
}
