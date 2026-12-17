function dispatch(el) {
  const source = el.closest("#pop") ? popAnchor : el;
  return viewport.from(source, () => dispatchCommand(el, source));
}
function dispatchCommand(el, anchor) {
  const act = el.dataset.do,
    [a, k, z] = act.split(":"),
    arg = act.slice(a.length + 1),
    i = +k;
  const p = pack(),
    sk = skillNow(),
    e = current(),
    ch = actor(),
    slot = place();
  if (el === popAnchor && !$("pop").hidden) {
    clearPop();
    return;
  }
  clearPop();
  if (cloud && cloud.action(a, anchor, arg)) return;

  if (a === "manageRoles") {
    if (cloud && faction() && p.actors.length) go(0);
    roleDesk();
    return;
  }
  const handling = ProfilePolicy.command(a, k, inRoleScope());
  if (handling === "blocked") return;
  if (handling === "profile") {
    roleActions(a, i);
    return;
  }
  if (variant === "B") {
    if (["focusDie", "partEdit", "config"].includes(a)) {
      editBatchDie();
      return;
    }
    if (a === "blockAdd") {
      addRule();
      return;
    }
  }
  if (variant === "A") {
    if (["config", "trial", "problems", "pipeline", "shutDock"].includes(a)) {
      openDock(a === "shutDock" ? "" : a);
      return;
    }
    if (["focusDie", "partEdit", "subjectEdit"].includes(a)) {
      openDock("config", false);
      return;
    }
    if (a === "blockAdd") {
      addRule();
      return;
    }
    if (a === "tab" || a === "untab") {
      switchDoc(i, a === "untab");
      return;
    }
    if (a === "trigger" && el.closest(".docBlock")) {
      openDock("config", false);
      return;
    }
  }
  switch (a) {
    case "showPipes":
      showRowView(arg);
      break;
    case "markEntry": {
      const record = getE(arg);
      if (batchChoice.has(record)) batchChoice.delete(record);
      else batchChoice.add(record);
      syncBatchChoice();
      break;
    }
    case "batchAll":
      if (chosenRows().length) batchChoice.clear();
      else for (const row of allRows()) if (!row.e.native||row.e.stack) batchChoice.add(row.e);
      syncBatchChoice();
      break;
    case "batchTime":
      menu(
        anchor,
        Object.entries(T)
          .map(([key, t]) => opt("manyTrigger:" + key, t, key))
          .join(""),
        true,
        true,
      );
      break;
    case "rowSubject":
    case "batchWho":
      menu(
        anchor,
        Object.entries(subjects)
          .map(([k, t]) => opt((a === "batchWho" ? "manySubject:" : "setSubject:") + k, t))
          .join(""),
      );
      break;
    case "manyTrigger":
      massUpdate("trigger", arg);
      break;
    case "manySubject":
      massUpdate("subject", arg);
      break;
    case "batchTail":
      sheet(
        "追加到所选 " + chosenRows().length + " 条脚本",
        input("cmd", "", "PLScript", ScriptLimits.length),
        ({ cmd }) => {
          if (!cmd.trim()) throw Error("请写入步骤");
          massUpdate(
            "line",
            plainLine(cmd)
              .trim()
              .replace(/^\|\s*/, ""),
          );
        },
        "追加",
      );
      break;
    case "find":
      searchProject();
      break;
    case "problem":
      closeAll();
      gotoRow(arg);
      break;
    case "close":
      dismissSheet();
      break;
    case "discard":
      closeAll();
      break;
    case "resume":
      $("discard")?.remove();
      q("#overlay input,#overlay textarea")?.focus();
      break;
    case "sidebar":
      toggleRail(!$("rail").classList.contains("reveal"));
      break;
    case "help":
      showHelp();
      break;
    case "undo":
      step(true);
      break;
    case "redo":
      step(false);
      break;
    case "prev":
      flip(-1);
      break;
    case "next":
      flip(1);
      break;
    case "modes":
      menu(
        anchor,
        Object.entries(variantNames)
          .map(([k, v]) => opt("mode:" + k, v, k, "", variant === k))
          .join(""),
      );
      break;
    case "mode":
      variantGo(k);
      break;
    case "docs":
      docs();
      break;
    case "filter":
      category = cats[i];
      lookup();
      actBtn("filter:" + i)?.focus({ preventScroll: true });
      break;
    case "copyRef":
      copyText(manual[i].line);
      break;
    case "use":
    case "append": {
      let x = manual[i];
      if (!x.line && e) {
        if (typeof e.raw === "string") {
          notify("原生简写使用固定时机，请先改用 PLScript");
          break;
        }
        closeAll();
        change(() => {
          if (x.subject) e.subject = x.subject;
          if (x.trigger) e.trigger = x.trigger;
        }, true);
        toMain();
      } else editLine(x.line, a === "append", x.trigger, x.subject);
      break;
    }
    case "preview":
      preview();
      break;
    case "export":
      menu(anchor, opt("draft", "可编辑草稿", "JSON", "out") + opt("game", "本地游戏卡包", "", "cards"));
      break;
    case "draft":
      saveDraft();
      break;
    case "game":
      gameExport();
      break;
    case "packs":
      menu(
        anchor,
        packs.map((x, j) => opt("pack:" + j, x.name, "", "", j === sel.p)).join("") +
          "<hr>" +
          opt("newPack", "新建卡包", "", "plus") +
          opt("openDraft", "打开草稿", "", "imp") +
          opt("edit:pack", "重命名卡包", "", "pen") +
          opt("statuses", "状态效果与上传") +
          opt("library", "公共段与选项"),
      );
      break;
    case "pack":
      sel.p = i;
      sel.a = pack().actors.length ? 0 : -1;
      sel.k = sel.e = 0;
      sel.d = -1;
      go(sel.a);
      break;
    case "newPack":
      sheet(
        "新建卡包",
        input("name", "", "卡包与阵营名称"),
        (o) => {
          const n = required(o.name);
          change(() => startPack(makePack(n)));
          toMain();
        },
        "新建",
      );
      break;
    case "openDraft":
      importDraft();
      break;
    case "edit":
      rename(k);
      break;
    case "actor":
      go(i);
      toMain();
      break;
    case "statuses":
      statuses();
      break;
    case "createStatus":
      statusEdit(-1);
      break;
    case "status":
      statusEdit(i);
      break;
    case "statusSvgNew":
      uploadIcon(-1);
      break;
    case "statusSvg":
      uploadIcon(i);
      break;
    case "clearIcon":
      showPendingIcon(null);
      break;
    case "statusAppend":
      addStatusScript();
      break;
    case "toggleRules":
      $("extraRules").hidden = !$("extraRules").hidden;
      if (!$("extraRules").hidden) q("#extraRules textarea").focus();
      break;
    case "statusImport":
      statusFile();
      break;
    case "removeStatus": {
      let n = statusKeys()[i];
      sheet(
        "删除状态",
        note("删除「" + n + "」的规则和词条。脚本中的引用仍需手动处理。"),
        () => {
          change(() => {
            delete p.status_rules[n];
            delete p.status_entries[n];
          }, true);
          statuses();
          return false;
        },
        "删除",
      );
      break;
    }
    case "library":
      library();
      break;
    case "newRun":
      libraryEdit(false, -1);
      break;
    case "newChoice":
      libraryEdit(true, -1);
      break;
    case "runEdit":
      libraryEdit(false, i);
      break;
    case "choiceEdit":
      libraryEdit(true, i);
      break;
    case "entryLibrary":
      readOnly("词条自带的定义", { runs: e.raw.operation.runs, choices: e.raw.operation.choices });
      break;
    case "removeLib":
      change(() => delete p[k][Object.keys(p[k])[+z]], true);
      library();
      break;
    case "aboutTeam":
      sheet(
        "阵营被动",
        note(
          "每方的同阵营角色共用一组被动，由一名存活代表登记。代表离场后由同阵营队友接替。@S 指当前代表，@S-A 指己方全体存活角色。",
        ),
      );
      break;
    case "pickSkill":
      menu(
        anchor,
        (faction() ? packPages(p) : ch.pages)
          .map((s, j) => opt("skill:" + j, s.name, s.passive ? "被动" : s.cost + " 费", "", j === sel.k))
          .join(""),
      );
      break;
    case "skill": {
      const tab = opened.findIndex((o) => o.page === pageAt(p,sel.a,i));
      if (tab >= 0 && variant === "A") switchDoc(tab);
      else go(sel.a, i);
      toMain();
      break;
    }
    case "newExtraSkill":
      if (faction() || !p.actors[sel.a]) return;
      if (ch.pages.filter(s => !s.passive).length >= 32) return notify("每名角色最多可保存 32 张技能卡，含额外技能。");
      sheet(
        "新建额外技能",
        input("n", "", "技能名称") + note("不占常规技能名额，不加入抽牌堆。初始费用为 0，可在技能页修改。"),
        ({ n }) => {
          const name = required(n);
          const extra = { ...skill(1, name), cost: 0, out_of_combat: true };
          remember();
          ch.pages.push(extra);
          go(sel.a, ch.pages.length - 1, -1);
          toMain();
        },
        "创建",
      );
      break;
    case "newPassive":
      sheet(
        "新建角色被动",
        input("n", "", "被动名称"),
        (o) => {
          let n = required(o.n);
          remember();
          let idx = ch.pages.findIndex((s) => !s.passive);
          if (idx < 0) idx = ch.pages.length;
          ch.pages.splice(idx, 0, passive(n));
          go(sel.a, idx);
          toMain();
        },
        "创建",
      );
      break;
    case "skillMenu":
      menu(
        anchor,
        opt("edit:skill", "重命名") +
          (active() ? opt("cloneSkill", "复制为额外技能") : "") +
          (sk.passive || sk.out_of_combat
            ? opt("removeSkill", "删除" + (sk.passive ? "被动" : "额外技能"), "", "trash")
            : "") +
          opt("moveSkill", "调整顺序"),
      );
      break;
    case "cloneSkill":
      change(() => {
        ch.pages.push({
          ...snap(sk),
          name: sk.name + " · 副本",
          id: "pls_" + hash(),
          out_of_combat: true,
        });
        sel.k = ch.pages.length - 1;
      });
      break;
    case "removeSkill":
      removeItem(ch.pages, sel.k, sk.name, () => {
        sel.k = sel.e = 0;
        sel.d = -1;
      });
      break;
    case "moveSkill":
      menu(
        anchor,
        ch.pages
          .map((s, j) =>
            !!s.passive === !!sk.passive
              ? opt("swap:" + j, s.name, j === sel.k ? "当前位置" : "移至此处")
              : "",
          )
          .join(""),
      );
      break;
    case "swap":
      move("skill", sel.k, i);
      break;
    case "range":
      menu(
        anchor,
        [0, 1, 2, 3]
          .map((n) => opt("setRange:" + n, ranges[n], "射程 " + n, "", sk.range === n))
          .join(""),
      );
      break;
    case "setRange":
      if (variant === "B") {
        if (sk.range !== i) change(() => (sk.range = i), true);
        break;
      }
      if (sk.range !== i) {
        remember();
        sk.range = i;
        qa('[data-do^="setRange:"]').forEach((b, n) => {
          b.classList.toggle("marked", n === i);
          b.setAttribute("aria-pressed", n === i);
        });
      }
      break;
    case "host":
      go(sel.a, sel.k, i);
      break;
    case "die":
      if (sel.d !== i) {
        const spot = i < 0 ? sk : sk.dice[i];
        go(sel.a, sel.k, i, Math.max(0, spot.entries.indexOf(recentRules.get(spot))));
      }
      break;
    case "type":
      if (slot.type !== k) {
        modifyDie((d) => (d.type = k));
        if (!current()) render(true);
      }
      break;
    case "grade":
      if (slot.parts[i]?.kind !== z)
        modifyDie((d) => {
          const part = d.parts[i] ?? { n: 1, at: 0 };
          part.kind = z;
          savePart(part);
          d.parts[i] = part;
        });
      break;
    case "areaPart":
      modifyDie((d) => {
        const part = d.parts[i];
        part.aoe = !part.aoe;
        savePart(part);
      });
      break;
    case "partOrder":
      menu(anchor, Array.from({length:slot.entries.length+slot.parts.length}, (_, at) =>
        opt("putPart:"+i+":"+at, "第 "+(at+1)+" 位", "", "", slot.parts[i].at+i===at)).join(""));
      break;
    case "putPart":
      modifyDie((d) => movePrintedPart(d, i, Number(z)));
      break;
    case "newPart":
      modifyDie((d) => d.parts.push({ n: 1, kind: "物理", at: d.entries.length }));
      break;
    case "removePart":
      modifyDie((d) => d.parts.splice(i, 1));
      break;
    case "level":
      if (slot.level !== i) modifyDie((d) => (d.level = i));
      break;
    case "points":
      showPoints = !showPoints;
      refreshDice();
      break;
    case "resetMax":
      modifyDie((d) => delete d.roll_max);
      break;
    case "printEdit":
      editPrinted();
      break;
    case "dieLeft":
    case "dieRight":
      move("die", sel.d, sel.d + (a === "dieLeft" ? -1 : 1));
      break;
    case "entryLeft":
    case "entryRight":
      move("entry", sel.e, sel.e + (a === "entryLeft" ? -1 : 1));
      break;
    case "newDie":
    case "cloneDie":
      change(() => {
        let j = a === "cloneDie" ? sel.d + 1 : sk.dice.length;
        sk.dice.splice(j, 0, a === "newDie" ? die("slash", 3, "") : snap(slot));
        sel.d = j;
        sel.e = 0;
        testing = false;
      }, true);
      break;
    case "removeDie":
      removeItem(sk.dice, sel.d, "第 " + (sel.d + 1) + " 骰", () => {
        sel.d = Math.min(sel.d, sk.dice.length - 1);
        sel.e = 0;
      });
      break;
    case "step": {
      let item = numEl(k);
      if (item) numberSet(k, +item.textContent + Number(z));
      break;
    }
    case "entry":
      if (i !== sel.e) go(sel.a, sel.k, sel.d, i);
      break;
    case "add":
    case "write":
      addRule();
      break;
    case "quick":
      startRule(arg);
      break;
    case "trigger":
      pickTime(anchor, arg, arg === "main" && !current());
      break;
    case "time":
      timeSet(arg);
      break;
    case "subject":
      showSubject = !showSubject;
      render(true);
      break;
    case "setSubject":
      showSubject = false;
      change(() => {
        e.subject = k;
        markDie(slot);
      }, true);
      break;
    case "entryMenu":
      menu(
        anchor,
        (sel.e > 0 ? opt("entryLeft", "前移词条") : "") +
          (sel.e + 1 < slot.entries.length ? opt("entryRight", "后移词条") : "") +
          opt("cloneEntry", "复制词条", "", "copy") +
          (!e.native||e.stack ? opt("damage", "计入伤害部分", "", "", e.damage_part) : "") +
          opt("removeEntry", "删除词条", "", "trash"),
      );
      break;
    case "damage":
      change(() => (e.damage_part = !e.damage_part), true);
      break;
    case "cloneEntry":
      change(() => {
        const j = ++sel.e;
        slot.entries.splice(j, 0, snap(e));
        for (let part of slot.parts || []) if (part.at >= j) part.at++;
        markDie(slot);
      }, true);
      break;
    case "removeEntry":
      removeItem(slot.entries, sel.e, "这条词条", () => {
        updatePartsAfterRemoval(slot, sel.e);
        sel.e = clamp(sel.e, 0, Math.max(0, slot.entries.length - 1));
      });
      break;
    case "native":
      readOnly("原生词条", getE(arg).raw);
      break;
    case "gate":
      readOnly("原生触发条件", e.raw.when);
      break;
    case "convert":
      editLine("");
      break;
    case "exampleMenu":
      menu(anchor, examples.map(([x, s, t], j) => opt("example:" + j, x, T[t])).join(""), true, true);
      break;
    case "example":
      if (e && !e.native && e.line.trim() && e.line !== examples[i][1])
        confirmDo(
          "使用配方",
          "将替换当前词条的步骤和时机，保留手写说明。",
          () => chooseExample(i),
          "替换",
        );
      else chooseExample(i);
      break;
    case "pipe":
      if (!current()) {
        addRule();
        commands(actBtn("pipe"));
      } else if (current().native) notify("当前为原生操作。请选择 PLScript 行或添加词条。");
      else commands(anchor);
      break;
    case "insert":
      insertCommand(arg);
      break;
    case "wrap":
      toggleWrap();
      break;
    case "pipeline":
      pipeVisible = !pipeVisible;
      anchor.classList.toggle("onPaper", pipeVisible);
      renderPipe();
      break;
    case "hint":
      applyHint(i);
      break;
    case "copy":
      copyText(e.line);
      break;
    case "copyData":
      copyText(qa("#overlay pre").at(-1).textContent);
      break;
    case "explain":
      explain();
      break;
    case "trial":
      testing = !testing;
      refreshTrial();
      if (testing) q(".trial").scrollIntoView({ block: "nearest" });
      break;
    case "retry":
      Object.assign(test, {
        hand: 3,
        energy: 0,
        hp: Math.min(14, ch.hp),
        burn: 10,
        tremor: 5,
        selfBurn: 0,
        selfTremor: 0,
        enemy: 24,
        turn: 1,
        speed: 3,
        otherSpeed: 2,
      });
      refreshTrial();
      break;
    case "replay":
      if (variant === "C") playFlow();
      else runTrace();
      break;
    case "locate":
      closeAll();
      focusCode(i);
      if (variant !== "C" && codeInput()) revealCursor(codeInput());
      break;
    case "jump":
    case "focus":
    case "inlineNew":
      gotoRow(arg);
      if (a === "inlineNew") addRule();
      break;
  }
}
