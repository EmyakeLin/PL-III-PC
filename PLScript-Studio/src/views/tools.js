function updateDock() {
  let area = $("dock");
  if (!area) return;
  area.hidden = !dock;
  const old = area.scrollTop;
  if (!dock) {
    area.innerHTML = "";
    return;
  }
  const e = current(),
    d = place();
  const name = {
    config: "配置",
    pipeline: "管道",
    trial: "试算",
    problems: "检查脚本结构",
    find: "全包查找",
  }[dock];
  let html = "";
  if (dock === "config") {
    html =
      (sel.d >= 0 ? '<div id="diceZone">' + diceConfig() + "</div>" : "") +
      times(e || { trigger: "" }) +
      (e
        ? '<div class="chooseRow"><span>主体</span><div class="pickList">' +
          Object.entries(subjects)
            .map(([k, v]) => choice("setSubject:" + k, v, e.subject === k))
            .join("") +
          "</div></div>"
        : "");
  } else if (dock === "problems") {
    const errors = allRows().flatMap(({ e, id, path }) =>
      issues(e).map((t) => btn("problem:" + id, "<b>" + esc(path) + "</b>" + esc(t), "textline")),
    );
    html = errors.join("") || note("未发现已检查的结构问题。条件、事件和最终效果仍需在游戏中验证。");
  } else if(e?.stack) html=note("在当前词条的指令数组上方点 [试算]，可逐步查看栈和结算结果。");
  else if (!e || e.native) html = note("选中一条 PLScript 后即可查看。");
  else if (dock === "pipeline") html = '<div id="pipeView"></div>';
  else if (dock === "trial") html = '<div id="try">' + trialContent(e) + "</div>";
  area.innerHTML =
    '<div class="spread dockHead"><b>' +
    name +
    "</b>" +
    tool("shutDock", "close", "关闭面板", "mini") +
    '</div><div class="dockBody">' +
    html +
    "</div>";
  if (dock === "config") syncControls();
  if (dock === "pipeline") renderPipe();
  icons(area);
  area.scrollTop = old;
}
function openDock(name, toggle = true) {
  return viewport.preserve(() => {
    dock = toggle && dock === name ? "" : name;
    testing = dock === "trial";
    pipeVisible = dock === "pipeline";
    updateDock();
  });
}
function gotoRow(addr, focus = true) {
  const [a, k, d, e] = pos(addr);
  if (variant === "C") {
    go(a, k, d, e);
    return;
  }
  go(a, k, d, e);
  const row = q(".docLine.current") || q(".docBlock.isBlock");
  row?.scrollIntoView({ block: "center" });
  if (focus) codeInput()?.focus({ preventScroll: true });
}
function searchProject() {
  sheet(
    cloud ? "查找当前角色" : "全包查找",
    '<input id="lookupAll" class="field" autocomplete="off" placeholder="查找角色、技能、时机、效果或脚本"><div id="hits"></div>',
    null,
    "",
    "big",
  );
  searchRows();
}
function searchRows() {
  const key = $("lookupAll").value.trim().toLowerCase();
  const list = allRows().filter(({ e, path }) =>
    matchingText([path, e.desc, e.line, T[e.trigger], e.trigger].join(" "), key),
  );
  const empty = allPages().filter(
    ([s, a]) =>
      ![s, ...s.dice].some((d) => d.entries.length) &&
      [s.name, pack().actors[a]?.name].join(" ").toLowerCase().includes(key),
  );
  $("hits").innerHTML =
    list
      .map(({ e, id, path }) =>
        btn(
          "problem:" + id,
          '<span class="quiet">' +
            esc(path + " · " + T[e.trigger]) +
            "</span><span>" +
            esc(e.desc || e.line) +
            "</span>",
          "findRow",
        ),
      )
      .join("") +
      empty
        .map(([s, a, k]) => btn("problem:" + a + ":" + k + ":-1:0", esc(s.name), "findRow"))
        .join("") || note("没有匹配的技能或词条");
}
