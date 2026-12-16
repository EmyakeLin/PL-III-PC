function preview() {
  function block(s, a, k) {
    const path = a + ":" + k;
    return (
      '<div class="cv"><div class="spread"><h3>' +
      esc(s.name) +
      "</h3>" +
      btn("jump:" + path, "编辑", "flat minor") +
      "</div>" +
      (!s.passive
        ? note(s.cost + " 费 · " + ranges[s.range] + (s.out_of_combat ? " · 战斗外" : ""))
        : "") +
      (s.description ? note(s.description) : "") +
      [s, ...s.dice]
        .map((d, j) => {
          const id = path + ":" + (j - 1);
          return (
            (j
              ? '<div class="previewDie">' +
                btn("jump:" + id, dieName(d), "textline face-" + d.type) +
                (d.printed_text ? note(d.printed_text) : "") +
                "</div>"
              : "") +
            d.entries
              .map((e, n) => {
                const desc = e.desc || "",
                  prefix =
                    typeof e.raw === "string" || /^\s*[【\[]/.test(desc) ? "" : T[e.trigger] + " · ";
                return btn(
                  "jump:" + id + ":" + n,
                  esc(prefix + desc) + (desc || !e.line ? "" : "<code>" + esc(e.line) + "</code>"),
                  "textline",
                );
              })
              .join("")
          );
        })
        .join("") +
      "</div>"
    );
  }
  sheet(
    pack().name + (cloud ? " · 角色预览" : " · 卡包预览"),
    '<span class="quiet">阵营被动</span>' + block(pack().team, -1, 0) +
    (pack().effects || []).map((s,i)=>'<span class="quiet">状态效果</span>' + block(s,-1,i+1)).join("") +
      pack()
        .actors.map(
          (a, i) =>
            "<h3>" +
            esc(a.name) +
            "　" +
            esc(a.title) +
            "　" +
            a.hp +
            " 生命 · " +
            (a.base_max_duels ?? a.rank + 1) +
            ' 交锋</h3><div class="cardView">' +
            a.pages.map((s, k) => block(s, i, k)).join("") +
            "</div>",
        )
        .join(""),
    null,
    "",
    "big",
  );
}
function readOnly(title, data) {
  sheet(
    title,
    textBlock(typeof data === "string" ? data : JSON.stringify(data, null, 2)) +
      btn("copyData", "复制", "outline"),
    null,
    "",
    "big",
  );
}
