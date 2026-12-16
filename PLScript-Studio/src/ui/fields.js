const btn = (act, html, cls = "", hint = "", extra = "") =>
  '<button type="button" class="' +
  cls +
  '" data-do="' +
  esc(act) +
  '" ' +
  (hint ? 'data-hint="' + esc(hint) + '" aria-label="' + esc(hint) + '"' : "") +
  " " +
  extra +
  ">" +
  html +
  "</button>";
const tool = (a, i, t, cls = "") => btn(a, ic(i), "tool " + cls, t);
const opt = (a, n, t = "", i = "", pick = false) =>
  btn(
    a,
    (i ? ic(i) : "") +
      "<u>" +
      esc(n) +
      "</u>" +
      (t ? '<span class="caption">' + esc(t) + "</span>" : "") +
      (pick ? ic("tick") : ""),
    "item icon" + (pick ? " pick" : ""),
  );
const input = (n, v, shown, len = 32) =>
  "<label>" +
  esc(shown) +
  '<input name="' +
  n +
  '" maxlength="' +
  len +
  '" value="' +
  esc(v) +
  '" class="field" autocomplete="off"></label>';
const titleBtn = (k, text, cls) =>
  btn(
    "edit:" + k,
    esc(text),
    cls,
    "编辑" + ({ name: "角色名", title: "称号", skill: "名称", pack: "卡包名" }[k] || "名称"),
  );
const number = (key, v, min = 0, max = 99, tag = "数值") =>
  '<span class="numtext" data-num="' +
  key +
  '" data-min="' +
  min +
  '" data-max="' +
  max +
  '" role="spinbutton" tabindex="0" aria-label="' +
  esc(tag) +
  '" aria-valuemin="' +
  min +
  '" aria-valuemax="' +
  max +
  '" aria-valuenow="' +
  v +
  '" data-hint="左右拖动或滚轮调整，点按输入">' +
  v +
  "</span>";
const nudge = (key, v, min, max, lbl) =>
  '<span class="nudge">' +
  btn("step:" + key + ":-1", ic("minus"), "", "减少" + lbl, v <= min ? "disabled" : "") +
  number(key, v, min, max, lbl) +
  btn("step:" + key + ":1", ic("plus"), "", "增加" + lbl, v >= max ? "disabled" : "") +
  "</span>";
