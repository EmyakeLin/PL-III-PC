let roleSession = null;
function inRoleScope() {
  return checkScope(roleSession, pack(), !$("overlay").hidden, $("page").inert);
}
function canUndo(back) {
  return revisions.canMove(back, inRoleScope());
}
function roleDesk() {
  const p = pack(),
    a = faction() ? null : actor();
  roleSession = { pack: p, person: a, rank: a?.rank, sprite: a?.sprite };
  const tools =
    '<div class="row flexwrap">' +
    (cloud ? "" : btn("newActor", ic("plus") + "新建角色", "outline minor")) +
    (a && !cloud
      ? btn("cloneActor", "复制角色", "flat minor") + btn("removeActor", "删除角色", "flat minor")
      : "") +
    '<span class="grow"></span>' +
    tool("profileUndo", "undo", "撤销角色改动") +
    tool("profileRedo", "redo", "重做角色改动") +
    "</div>";
  const pane = a
    ? input("name", a.name, "角色名称", cloud ? 24 : 60) +
      input("title", a.title || "", "称号", cloud ? 48 : 60) +
      '<label>生命上限<input name="health" inputmode="numeric" class="field" maxlength="3" value="' +
      a.hp +
      '"></label><div class="pickList">' +
      ranks
        .slice(0, a.rank === 4 ? 5 : 4)
        .map((r, i) => choice("roleRank:" + i, r, i === a.rank))
        .join("") +
      '</div><div id="rankNote" class="info"></div><div class="row flexwrap">' +
      (cloud ? input("color",a.color,"代表色",7) : "") +
      '<span id="rolePreview">'+vectorImage(a.sprite?.data)+'</span>'+
      btn("roleArt", ic("imp") + "角色 SVG", "outline") +
      '<span id="artName" class="quiet">' +
      esc(a.sprite?.name || "") +
      "</span>" +
      btn("clearRoleArt", "移除", "flat quiet", "", 'id="removeArt" ' + (a.sprite ? "" : "hidden")) +
      "</div>"
    : note("可新建角色，或先在左侧选中已有角色。");
  sheet(
    "角色资料",
    tools + pane,
    a
      ? ({ name, title, health, color }) => {
          if (!inRoleScope() || actor() !== a || roleSession.person !== a)
            throw Error("角色已切换，请重新打开资料。");
          name = required(name);
          if (cloud && !/^#[0-9a-f]{6}$/i.test(color)) throw Error("代表色请填写六位十六进制色值，如 #087964。");
          if (!/^[1-9]\d{0,2}$/.test(health)) throw Error("生命上限应为 1 到 999 的整数");
          const { rank, sprite } = roleSession,
            limit = sizes[rank],
            regular = a.pages.filter((s) => !s.passive && !s.out_of_combat);
          if (rank !== a.rank && regular.length > limit && !roleSession.accept) {
            $("rankNote").innerHTML =
              "降低位阶会移除 " +
              esc(
                regular
                  .slice(limit)
                  .map((x) => x.name)
                  .join("、"),
              ) +
              "。" +
              btn("rankConfirm", "确认移除并保存", "flat minor");
            return false;
          }
          remember();
          const old = skillNow();
          if (rank !== a.rank) {
            let i = 0;
            a.pages = a.pages.filter((s) => s.passive || s.out_of_combat || ++i <= limit);
            for (let n = regular.length; n < limit; n++) a.pages.push(skill(n + 1));
          }
          Object.assign(a, { name, title: title.trim(), hp: +health, rank });
          if (cloud) a.color = color;
          if (sprite) a.sprite = sprite;
          else delete a.sprite;
          if (!a.pages.includes(old)) {
            sel.k = sel.e = 0;
            sel.d = -1;
          } else sel.k = a.pages.indexOf(old);
          render(true);
        }
      : null,
    cloud ? "应用到草稿" : "保存角色资料",
  );
  actBtn("profileUndo").disabled = !canUndo(true);
  actBtn("profileRedo").disabled = !canUndo(false);
}
function roleActions(key, i) {
  if (!inRoleScope()) return;
  const a = roleSession.person;
  if (key === "profileUndo" || key === "profileRedo") {
    step(key === "profileUndo");
    return;
  }
  if (key === "newActor") {
    defaultActor();
    return;
  }
  if (key === "createRank" && $("rankHint")) {
    chosenRank = i;
    qa('[data-do^="createRank:"]').forEach((b, j) => {
      b.classList.toggle("marked", i === j);
      b.setAttribute("aria-pressed", i === j);
    });
    $("rankHint").textContent = sizes[i] + " 张技能 · " + (i + 1) + " 次交锋";
    return;
  }
  if (!a || actor() !== a) return;
  if (key === "roleRank") {
    roleSession.rank = i;
    roleSession.accept = false;
    qa('[data-do^="roleRank:"]').forEach((b, n) => {
      b.classList.toggle("marked", i === n);
      b.setAttribute("aria-pressed", i === n);
    });
    $("rankNote").textContent = sizes[i] + " 张常规技能";
    q("#overlay form").dataset.changed = "1";
    return;
  }
  if (key === "rankConfirm") {
    roleSession.accept = true;
    q("#overlay form").requestSubmit();
    return;
  }
  if (key === "roleArt" || key === "clearRoleArt") {
    const session = roleSession;
    const show = (s) => {
      if (!inRoleScope() || roleSession !== session || !$("artName")) return;
      session.sprite = s;
      $("artName").textContent = s?.name || "";
      $("rolePreview").innerHTML = vectorImage(s?.data);
      $("removeArt").hidden = !s;
      q("#overlay form").dataset.changed = "1";
    };
    if (key === "clearRoleArt") show(null);
    else chooseFile(".svg", (s, name) => show({ name, data: checkSvg(s) }));
    return;
  }
  if (key === "cloneActor") {
    change(() => {
      const b = snap(a);
      b.id = "pls_" + hash();
      b.name += " · 副本";
      b.pages.filter((x) => !x.passive).forEach((s) => (s.id = "pls_" + hash()));
      pack().actors.push(b);
      sel.a = pack().actors.length - 1;
    });
    closeAll();
    return;
  }
  if (key === "removeActor")
    removeItem(pack().actors, sel.a, a.name, () => {
      sel.a = pack().actors.length ? 0 : -1;
      sel.k = sel.e = 0;
      sel.d = -1;
    });
}
