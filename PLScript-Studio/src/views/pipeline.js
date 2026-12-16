function flowHeader(e) {
  const s = skillNow(),
    short = typeof e?.raw === "string";
  return (
    '<div class="aboveFlow">' +
    contextRow() +
    skillHead() +
    (active() ? '<div class="skillBase"><div id="diceZone">' + flowDice() + "</div></div>" : "") +
    ruleTabs() +
    '<div class="flowWhen">' +
    (short ? '<span class="caption">原生简写</span>' : times(e || { trigger: "" })) +
    (e
      ? '<div class="row">' +
        (short
          ? ""
          : btn(
              "subject",
              "主体 · " + esc(subjects[e.subject] || e.subject) + ic("down"),
              "flat quiet",
            )) +
        (e.raw?.when ? btn("gate", "附加条件", "flat quiet") : "") +
        (e.damage_part ? '<span class="origin">程序伤害</span>' : "") +
        tool("entryMenu", "more", "词条操作", "mini") +
        "</div>"
      : "") +
    "</div>" +
    (cloud ? '<div class="authorRow">'+entryMode(e)+"</div>" : "") +
    (e && showSubject
      ? '<div class="pickList">' +
        Object.entries(subjects)
          .map(([k, v]) => choice("setSubject:" + k, v, k === e.subject))
          .join("") +
        "</div>"
      : "") +
    (short
      ? '<p class="info">' + esc(e.raw) + "</p>"
      : e
        ? descriptionField(e)
        : s.description && sel.d === -1
          ? '<p class="info">' + esc(s.description) + "</p>"
          : "") +
    "</div>"
  );
}
function flowDice() {
  return (
    '<div class="flowDice">' +
    dieTabs() +
    '<div class="pickList rangeList">' +
    ranges.map((r, i) => choice("setRange:" + i, r, skillNow().range === i)).join("") +
    "</div></div>" +
    diceConfig()
  );
}

function flowSurface() {
  const e = current();
  if (e?.native) wideFlow = false;
  document.body.classList.toggle("reading", wideFlow);
  const content = e?.stack ? stackPanel(e) : e?.native
    ? '<div class="cluster">' + source(e) + btn("convert", "改用 PLScript", "outline") + "</div>"
    : '<div id="inlineArea"></div>';
  const controls = flowHeader(e) + content;
  return '<div class="desk flowDesk"><article class="work">' + controls + "</article></div>";
}
