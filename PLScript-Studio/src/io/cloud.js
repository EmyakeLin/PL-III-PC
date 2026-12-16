// One authenticated character per document. The server owns identity, revision and publication.
function createCloud() {
  const query = new URLSearchParams(location.search);
  const id = query.get("character") || "";
  let revision, sharedRevision, container=query.get("pack")||"", loading = true, saving = false, book = {}, baseline, info;
  const home = () => "./" + (container ? "?pack=" + encodeURIComponent(container) : "");
  function status() {
    if (saving) return "保存中…";
    return dirty ? "有未保存的改动" : faction() ? (sharedRevision ? "共用第 "+sharedRevision+" 稿":"卡包共用") : "第 " + revision + " 稿";
  }
  async function api(command, payload = {}) {
    const response = await fetch("./api", {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: { "Content-Type": "application/json", "X-PLScript": "editor" },
      body: JSON.stringify({ command, pack: id, id:container, digest: revision, shared_revision:sharedRevision, ...payload }),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = Error(result.error || "服务暂时不可用，请稍后再试。");
      error.status = response.status;
      throw error;
    }
    return result;
  }
  async function open() {
    if (!id && !container) return location.replace("./");
    $("page").inert = true;
    $("switch").hidden = true;
    $("main").textContent = "正在打开草稿…";
    try {
      const data = await api(id ? "workbench" : "open_shared");
      const shared=data.shared.data;
      sharedRevision=data.shared.revision;
      const { passive_skills=[], skills=[], rank, max_hp, portrait, _studio = {}, ...base } = data.character||{};
      revision = data.revision;
      container = base.community_pack || container;
      book = data.book;
      info = { ...data.info, team: "0", hosted: true, packs: { 0: data.faction } };
      if (id && (base.id !== id || !rankIds.includes(rank))) throw Error("角色资料与当前编辑器版本不符。");
      for (const k of Object.keys(T)) if (!info.triggers.includes(k)) delete T[k];
      for (const k of info.triggers) T[k] ||= k;
      for (let i = examples.length - 1; i >= 0; --i)
        if (!T[examples[i][2]] || /Stat\.HandCount|Effect\.Energy\b/.test(examples[i][1])) examples.splice(i, 1);
      const p = makePack(data.faction);
      p.team=fromSkill(shared.faction_passives[0],true);
      p.status_rules=shared.status_rules;
      p.effects=Object.keys(p.status_rules).map(n=>createEffectPage(n,(shared.status_entries[n]||[]).map(fromSpec)));
      p.packLibrary=shared._studio||{};
      const local = id ? _studio : p.packLibrary;
      p.runs = local.runs || {};
      p.choices = local.choices || {};
      const pages = [...passive_skills.map(s => fromSkill(s, true)), ...skills.map(s => fromSkill(s, false))];
      for (const s of (id ? pages : packPages(p))) for (const slot of [s,...s.dice]) for (const e of slot.entries) {
        const op = e.raw?.operation;
        if (!op) continue;
        for (const group of ["runs", "choices"]) {
          for (const [name,value] of Object.entries(op[group] || {})) {
            if (Object.hasOwn(p[group],name) && JSON.stringify(p[group][name]) === JSON.stringify(value))
              delete op[group][name];
          }
        }
      }
      if (id) p.actors.push({ ...base, hp: max_hp, rank: rankIds.indexOf(rank), pages,
        ...(portrait ? {sprite:{data:portrait,name:base.name+".svg"}}:{}) });
      packs = [p];
      if (id) {
        sel.k = pages.findIndex(s => !s.passive);
        sel.d = pages[sel.k].entries.length ? -1 : 0;
      } else Object.assign(sel,{a:-1,k:0,d:-1,e:0});
      document.title = (base.name||p.name) + " · PLScript 创作室";
      baseline = JSON.stringify(p);
      loading = false;
      render();
      $("page").inert = false;
      $("switch").hidden = false;
      if (query.get("new")==="effect") {
        query.delete("new");
        history.replaceState(null,"","?"+query.toString());
        editEffect();
      }
      window.addEventListener("beforeunload", (ev) => {
        if (!dirty && !saving) return;
        ev.preventDefault();
        ev.returnValue = "";
      });
    } catch (err) {
      loading = true;
      if (err.status === 401) return location.replace("./");
      $("page").inert = false;
      $("main").innerHTML = '<div class="cluster">' + note(err.message) + '<a href="./">返回创作室</a></div>';
    }
  }
  function library() {
    const rows = Object.entries(book);
    return (rows.length ? '<details><summary>账号与已转正的公共段 · ' + rows.length + '</summary>' +
      rows.map(([name, item]) => '<p><code>Run ' + esc(name) + '</code> · ' + esc(item.pack) + '</p>' + textBlock(item.line)).join("") + '</details>' : "") +
      note("以下定义随当前草稿保存。跨角色共用的公共段可在卡包页管理。");
  }
  function directory() {
    const local = Object.fromEntries(Object.entries(pack().runs).map(([name,line]) =>
      [name, { line, pack: actor().name + " · 角色草稿", version: revision }]));
    return { ...book, ...local };
  }
  async function refreshBook() {
    book = (await api("book")).book;
    return directory();
  }
  function operation(line, source = {}) {
    if (!line.trim()) throw Error("有空白词条，请填写脚本或移除该词条。");
    if (/Stat\.HandCount|Effect\.Energy\b/.test(line)) throw Error("手牌数和能源扩展只支持离线样稿。");
    const op = { ...snap(source), plscript: line };
    for (const key of ["runs", "choices"])
      if (source[key]) op[key] = snap(source[key]);
    // Include only the character definitions used here. Account segments are linked by the server.
    const seen = new Set();
    function link(text) {
      for (const m of text.replace(/"(?:[^"\\]|\\.)*"/g, '""').matchAll(/(?:^|\|)\s*(Run|Choose)\s+([\p{L}\p{N}_.-]+)/gu)) {
        const key = m[1] === "Run" ? "runs" : "choices", name = m[2];
        if (seen.has(key+"."+name)) continue;
        seen.add(key+"."+name);
        if (!Object.hasOwn(op[key] || {}, name)) {
          if (!Object.hasOwn(pack()[key], name)) continue;
          (op[key] ??= {})[name] = snap(pack()[key][name]);
        }
        if (key === "runs") link(op[key][name]);
        else for (const item of op[key][name].options) link(item.then.plscript);
      }
    }
    link(line);
    return op;
  }
  function entrySpec(e) {
    if (e.native && !e.stack) {
      if (typeof e.raw === "string") return e.raw;
      const out = snap(e.raw);
      if (e.trigger !== out.trigger) out.trigger = e.trigger;
      if (e.subject !== (out.subject || "owner")) out.subject = e.subject;
      if (e.desc !== (out.description || "原生词条")) out.description = e.desc;
      return out;
    }
    if (!e.desc.trim() && !e.raw) throw Error("请填写词条说明，触发时机为「" + (T[e.trigger] || e.trigger) + "」。");
    return withEntryFields(e, e.stack ? stackSpec(e) : {
      operation: operation(e.line, e.raw?.operation),
      ...(e.stackText ? {studio_other:e.stackText} : {}),
    });
  }
  function damage(part) {
    return part.script ? entrySpec(part.script) : printedValue(part);
  }
  function dieSpec(d) {
    return { ...dieFields(d), entries: printedEntries(d,entrySpec) };
  }
  function serialize() {
    const a = actor();
    if (a.id !== id || pack().actors.length !== 1) throw Error("请从卡包重新打开要修改的角色。");
    function page(s) {
      try {
        const row = { ...pageFields(s), entries: s.entries.map(entrySpec) };
        if (!s.passive) {
          row.cost = s.cost;
          row.range_level = s.range;
          if (s.out_of_combat) row.out_of_combat = true;
          row.dice = s.dice.map((d,i) => {
            try {
              return dieSpec(d);
            } catch (err) { throw Error("第 " + (i+1) + " 骰 · " + err.message); }
          });
        }
        return row;
      } catch (err) { throw Error(s.name + " · " + err.message); }
    }
    const { pages, hp, sprite, rank, ...fields } = a;
    return { ...fields, rank:rankIds[rank], max_hp:hp, portrait:sprite?.data || null,
      skills:a.pages.filter(s=>!s.passive).map(page), passive_skills:a.pages.filter(s=>s.passive).map(page),
      library:{runs:pack().runs, choices:pack().choices} };
  }
  function serializeShared() {
    const p=pack(), groups={};
    function compile(s) {
      try {return s.entries.map(entrySpec);}
      catch (err) {throw Error(s.name+" · "+err.message);}
    }
    for (const s of p.effects) if(s.entries.length) groups[s.name]=compile(s);
    return { faction_passives:[{...pageFields(p.team),entries:compile(p.team)}],status_rules:p.status_rules,
      status_entries:groups,_studio:id ? p.packLibrary : { runs:p.runs, choices:p.choices } };
  }
  function backup() {
    const p=snap(pack());
    for (const page of p.effects) p.status_entries[page.name]=page.entries.map(e =>
      withEntryFields(e, e.stack ? stackSpec(e) : {operation:{...e.raw?.operation,plscript:e.line},
        ...(e.stackText ? {studio_other:e.stackText} : {})}));
    delete p.effects;
    return p;
  }
  function language() {
    if (!info) return null;
    const names=Object.keys(pack().status_rules);
    return { ...info, words:[...info.words,...names.map(k=>"Effect."+k)],
      effects:{...info.effects,...Object.fromEntries(names.map(n=>[n,n]))},
      trialEffects:[...info.trialEffects,...names] };
  }
  async function save() {
    if (saving || loading || !dirty) return;
    const snapshot = JSON.stringify(pack());
    try {
      if (snapshot === baseline) { dirty = false; return; }
      saving = true;
      histButtons();
      const last=JSON.parse(baseline),p=pack();
      const changed = keys=>keys.some(k=>JSON.stringify(last[k])!==JSON.stringify(p[k]));
      const roleChange=id && changed(["actors","runs","choices"]);
      const sharedChange=!id || changed(["team","status_rules","effects"]);
      const result = await api(roleChange ? "save_character" : "save_shared", {
        ...(roleChange ? {draft:serialize()} : {}),...(sharedChange ? {shared:serializeShared()} : {}) });
      if (roleChange) revision=result.revision;
      sharedRevision=result.shared_revision;
      baseline = snapshot;
      dirty = JSON.stringify(pack()) !== snapshot;
      document.title = actor().name + " · PLScript 创作室";
      notify((roleChange ? (sharedChange ? "角色与卡包共用内容":"角色草稿") : "卡包共用内容")+"已保存" + (dirty ? "，仍有后续改动" : "，发布版本未变"));
    } catch (err) {
      const retry = err.status === 401 || err.status === 409;
      sheet("草稿未保存", note(err.message) + (retry ?
        note("当前编辑内容仍然保留。请先下载备份，再打开账号中的最新版本。") +
        '<a target="_blank" rel="noopener" href="'+esc(home())+'">在新标签页打开卡包</a>' : "") +
        btn("backupCloud", "下载草稿备份", "outline"));
    } finally {
      saving = false;
      histButtons();
    }
  }
  function trialFixture() {
    const fixture = { status_entries: {} };
    // The operation under test is passed separately. Other draft scripts must not fire here.
    if (active() && skillNow().dice.length) {
      const s = skillNow();
      fixture.skill = { name: s.name || "试算", cost: s.cost, range_level: s.range,
        dice: s.dice.map(d => ({ ...dieFields(d),
          entries: (d.parts || []).filter(part => !part.script).map(printedValue) })) };
      fixture.index = Math.max(sel.d, 0);
    }
    for (const page of pack().effects || []) {
      if (!page.entries.length || (effectPage() && skillNow() === page)) continue;
      try { fixture.status_entries[page.name] = page.entries.map(entrySpec); }
      catch (err) { throw Error("试算状态 " + page.name + " · " + err.message); }
    }
    return fixture;
  }
  async function trial(command, edit, req) {
    const op = edit.program ? {} : operation(edit.line, edit.library || current()?.raw?.operation);
    delete op.plscript;
    const host = sel.d >= 0 ? "dice" : active() ? "skill" : "passive";
    const custom_rules=Object.fromEntries(Object.entries(pack().status_rules).map(([name,{icon_svg,...r}])=>[name,r]));
    return api(command, { host, custom_rules, fixture: command === "check" ? {} : trialFixture(), edit: { line:edit.line, program:edit.program, desc:edit.desc || "", trigger:edit.trigger,
      subject:edit.subject, library:op, metadata:true, damage_part:!!edit.damage_part },
      inputs:req.inputs, pick:req.pick, axis:req.axis, points:req.points });
  }
  async function trialHit() {
    try {
      const custom_rules=Object.fromEntries(Object.entries(pack().status_rules).map(([name,{icon_svg,...r}])=>[name,r]));
      const result=await api("run", {host:"dice",custom_rules,fixture:trialFixture(),edit:{hit:dieSpec(place())},inputs:{}});
      sheet("命中试算",note("以当前骰面和词条对试算目标结算一次完整命中。")+showCalculation(result));
    } catch (error) { notify(error.message); }
  }
  function action(name, anchor, arg) {
    if(stackButtons.has(name)){stackAction(name,arg,anchor);return true;}
    switch(name) {
      case "trialHit": trialHit(); break;
      case "rolePage": if(pack().actors[0]?.pages[arg]) {go(0,Number(arg));toMain();}break;
      case "statuses": sharedMenu(anchor);break;
      case "createStatus": editEffect();break;
      case "effectSettings": if (effectPage()) editEffect(sel.k-1);break;
      case "openEffect": openEffect(Number(arg));break;
      case "copyEffect": if(effectPage()) copyText("Effect."+skillNow().name);break;
      case "importEffects": importEffects();break;
      case "stackGuide": window.open("./stack","_blank","noopener");break;
      case "newDie":
      case "cloneDie":
        if (skillNow().dice.length < 8) return false;
        notify("云端每张技能最多 8 枚骰子。"); break;
      case "removeDie":
        if (skillNow().dice.length > 1) return false;
        notify("云端技能需保留至少 1 枚骰子。"); break;
      case "packs": menu(anchor, opt("homeCloud", "返回卡包", "", "left") +
        opt("backupCloud", "下载草稿备份", "JSON", "out") + opt("offlineCloud", "下载完整离线工作台", "HTML", "out")); break;
      case "homeCloud": location.assign(home()); break;
      case "backupCloud": saveDraft(true); break;
      case "offlineCloud": {
        const a=document.createElement("a");
        a.href="./offline"; a.download="PLScript-Studio.html"; a.click(); break;
      }
      case "saveCloud": save(); break;
      case "reference": window.open("./reference","_blank","noopener"); break;
      case "help": sheet("云端创作室", note("Ctrl S 保存当前草稿。返回卡包后可发布、提交审核或恢复旧稿。") +
        note("每条词条独立选择 [PLScript] 或 [原生栈]。切换后保留另一份草稿，发布时只执行当前选择。原生栈只需要填写 code 数组。") +
        note("按 Ctrl I 打开 PLScript Helper。查词在浏览器内完成，点 [检查] 或 [试算] 才会把当前操作交给创作室服务器。") +
        note("左栏 [状态效果] 旁点 [新建]。填写名称后可选填层数上限、上传 SVG，再用管道编辑状态词条。状态由持有它的角色触发。") +
        note("阵营被动和状态由全包共用。首次发布角色时一起发布，之后也可在卡包页单独提交共用改动。") +
        btn("offlineCloud","下载完整离线工作台","outline")); break;
      default: return false;
    }
    return true;
  }
  return {open, status, library, action, backup, save, trial, directory, refreshBook, get info(){return language();}, get book(){return book;},
    get loaded(){return !loading;},get saving(){return saving;}};
}
