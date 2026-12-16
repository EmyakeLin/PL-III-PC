// A status is a pack-owned document. Its entries share the normal script editor.
function vectorImage(svg,alt="") {
  return svg ? '<img class="artPreview" alt="' + esc(alt) +
    '" src="data:image/svg+xml;charset=utf-8,' + esc(encodeURIComponent(svg)) + '">' : "";
}
function sharedNav() {
  const pages = pack().effects;
  return btn("homeCloud",ic("left")+"返回卡包","item") +
    '<hr><div class="navLabel">卡包共用</div>' +
    btn("actor:-1","阵营被动","item gname"+(faction() && !sel.k ? " pick" : "")) +
    '<div class="navLabel">' + btn("statuses","状态效果"+(pages.length ? " · "+pages.length : ""),"flat minor","查找或导入状态") +
    btn("createStatus",ic("plus")+"新建","flat minor","新建状态") + "</div>" +
    pages.map(({name},i)=>btn("openEffect:"+i,vectorImage(pack().status_rules[name].icon_svg) +
      "<u>"+esc(name)+"</u>","item effectTab"+(effectPage() && sel.k===i+1?" pick":""))).join("");
}
function effectHeading(s) {
  return btn("effectSettings",vectorImage(pack().status_rules[s.name]?.icon_svg)+esc(s.name)+ic("pen"),
    "flat effectHeading","编辑状态设置") + btn("copyEffect","Effect."+esc(s.name),"flat quiet minor","复制效果名称");
}
function openEffect(i) {
  go(-1,i+1,-1,0);
  toMain();
}
function sharedMenu(anchor) {
  menu(anchor, opt("createStatus","新建状态","","plus")+opt("importEffects","导入状态 JSON","","imp")+
    pack().effects.map((s,i)=>opt("openEffect:"+i,s.name,"Effect."+s.name)).join(""),true,true);
}
function ensureEffectName(raw) {
  const name=safeName(raw);
  if (!/^[\p{L}_][\p{L}\p{N}_]{0,39}$/u.test(name))
    throw Error("限 40 个汉字、字母、数字或下划线，首位不能是数字。");
  if (Object.hasOwn(lib.EFFECTS,name) || Object.values(lib.EFFECTS).includes(name)
      || ["HP","MaxHP","Shield","Speed","Fatal","HandCount","Energy"].includes(name)) throw Error("这个名称已有用途，请换一个名称。");
  return name;
}
function createEffectPage(name,entries=[]) {
  return {...passive(name,entries),id:"effect-"+name};
}
function editEffect(index=-1) {
  const p=pack(), record=p.effects[index], rule=record ? p.status_rules[record.name] : {};
  const selected = v => v ? "clear" : "keep";
  const body = (record ? note("脚本中使用 Effect."+record.name) :
    input("key","","状态名称",40)+'<div class="info" id="effectField">输入名称后即可查看脚本写法。</div>') +
    input("description",rule.description||"","效果说明",400) +
    input("cap",rule.cap??"","层数上限 · 留空不限",6) +
    '<div class="cluster" id="persistence">'+
    choice("retention:keep","保留层数",!rule.turn_end)+choice("retention:clear","回合结束清空",rule.turn_end) +
    '</div><div class="cluster" id="effectArtwork"></div>'+
    '<details class="stackRules" '+(rule.per_stack ? "open":"")+'><summary>每层修正</summary><div class="pairFields">'+
    input("speed",rule.per_stack?.speed??"","速度",4)+input("final_score",rule.per_stack?.final_score??"","最终点数",4) +
    '</div></details>'+ (record ? btn("deleteEffect","删除状态","flat danger") : note("创建后可直接写状态词条。只用来计数时，留空即可。"));
  let icon=rule.icon_svg, mode=selected(rule.turn_end);
  sheet(record ? record.name+" · 状态设置" : "新建状态",body,(values)=>{
    if (pack()!==p || (record && p.effects[index]!==record)) throw Error("编辑对象已改变，请重新打开。");
    const name=record?.name || ensureEffectName(values.key);
    if (!record && Object.hasOwn(p.status_rules,name)) throw Error("卡包中已有同名状态。");
    if (!record && p.effects.length>=64) throw Error("每个卡包最多 64 个自定义状态。");
    if (values.cap && !/^[1-9]\d{0,5}$/.test(values.cap)) throw Error("请输入正整数上限。");
    const next={description:values.description.trim()};
    if (values.cap) next.cap=Number(values.cap);
    if (icon) next.icon_svg=icon;
    if (mode==="clear") next.turn_end=true;
    for (const field of ["speed","final_score"]) {
      const value=values[field].trim();
      if (!value) continue;
      if (!/^[+-]?\d{1,3}$/.test(value)) throw Error("每层修正请填写 -999 至 999 之间的整数。");
      if (+value) (next.per_stack??={})[field]=+value;
    }
    remember();
    p.status_rules[name]=next;
    if (!record) p.effects.push(createEffectPage(name));
    if (record) render(true);
    else openEffect(p.effects.length-1);
  },record ? "应用到草稿":"创建并编辑");
  const form=q("#overlay form"), artwork=$("effectArtwork"), key=form.elements.key;
  const draw=()=>{artwork.innerHTML=vectorImage(icon)+btn("chooseEffectArt",ic("imp")+(icon?"更换 SVG":"上传状态 SVG"),"outline")+
     (icon ? btn("clearEffectArt","移除","flat quiet"):"");icons(artwork);};
  draw();
  if (key) key.oninput=()=>{
    $("effectField").textContent=key.value.trim() ? "Apply Effect."+key.value.trim()+" +1 -> @S" : "输入名称后即可查看脚本写法。";
  };
  form.addEventListener("click",ev=>{
    const name=ev.target.closest("[data-do]")?.dataset.do;
    if (!name) return;
    if (name.startsWith("retention:")){
      mode=name.split(":")[1];
      qa("[data-do]",$("persistence")).forEach(b=>{
        const on=b.dataset.do===name;
        b.classList.toggle("marked",on);
        b.setAttribute("aria-pressed",String(on));
      });
    } else if (name==="chooseEffectArt") {
      chooseFile(".svg",(s)=>{
        if (!form.isConnected || pack()!==p) return;
        icon=checkSvg(s,true);
        form.dataset.changed="1";
        draw();
      });
      ev.stopPropagation();
      return;
    } else if (name==="clearEffectArt") { icon=undefined; draw(); }
    else if (name==="deleteEffect" && record) {
      confirmDo("删除 "+record.name,"该状态的图标与词条将一并移除。请核对其他脚本里的引用。",()=>{
        remember();
        p.effects.splice(index,1);
        delete p.status_rules[record.name];
        batchChoice.clear();
        Object.assign(sel,{a:-1,k:0,d:-1,e:0});
        closeAll();
        render();
      },"删除");
    } else return;
    form.dataset.changed="1";
    ev.stopPropagation();
  });
}
function importEffects() {
  chooseFile(".json",text=>{
    const data=parseJSON(text);
    const named=typeof data.name==="string";
    const {name,entries=[],...rest}=data;
    const rules=named ? {[name]:rest} : data.status_rules||{};
    const groups=named ? {[name]:entries} : data.status_entries||{};
    const names=[...new Set([...Object.keys(rules),...Object.keys(groups)])];
    if (!names.length || names.length+pack().effects.length>64) throw Error("请导入 1 至 64 个状态，且不超过卡包容量。");
    const result=names.map(n=>{
      if (n!==ensureEffectName(n) || Object.hasOwn(pack().status_rules,n)) throw Error("名称无效或已存在 · "+n);
      const r=rules[n]||{}, list=groups[n]||[];
      if (!structured(r) || Object.keys(r).some(k=>!["description","cap","icon_svg","turn_end","per_stack"].includes(k)) ||
        (r.description!=null && typeof r.description!=="string") ||
        (r.cap!=null && (!Number.isInteger(r.cap) || r.cap<1 || r.cap>999999)) ||
        (r.per_stack && (!structured(r.per_stack) || Object.keys(r.per_stack).some(k=>!["speed","final_score"].includes(k) || !Number.isInteger(r.per_stack[k]) || Math.abs(r.per_stack[k])>999))) ||
        (r.turn_end!=null && typeof r.turn_end!=="boolean")) throw Error("请检查状态说明、层数上限和每层修正 · "+n);
      if (r.icon_svg) r.icon_svg=checkSvg(r.icon_svg,true);
      if (!Array.isArray(list)||list.some(x=>!Object.hasOwn(T,x?.trigger)||!Object.hasOwn(subjects,x.subject||"owner")||
          typeof x.description!=="string"||!(x.operation?.op==="program"
            ? Array.isArray(x.operation.code)&&Object.keys(x.operation).every(k=>["op","code","damage_part"].includes(k))
            : typeof x.operation?.plscript==="string"&&Object.keys(x.operation).every(k=>["plscript","damage_part","runs","choices"].includes(k)))))
        throw Error("请检查状态词条的触发时机、主体和操作格式。");
      return [createEffectPage(n,list.map(fromSpec)),r];
    });
    const start=pack().effects.length;
    remember();
    for (const [page,rule] of result) {pack().effects.push(page);pack().status_rules[page.name]=rule;}
    openEffect(start);
    notify("已添加 "+result.length+" 个状态到草稿");
  });
}
