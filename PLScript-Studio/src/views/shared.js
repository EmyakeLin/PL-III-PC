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
function mergeStatuses(p, {keys,rules,rows}) {
  for(const name of keys) {
    const i=p.effects.findIndex(s=>s.name===name);
    const entries=Object.hasOwn(rows,name) ? rows[name].map(fromSpec) : [];
    const page=createEffectPage(name,entries);
    p.status_rules[name]=snap(rules[name] || {});
    if(i<0) p.effects.push(page);
    else p.effects[i]=page;
  }
}
function importEffects() {
  const p=pack();
  chooseFile(".json",(text,file)=>{
    const data=statusPayload(parseJSON(text),file.replace(/\.json$/i,""));
    const {keys}=data;
    if(!keys.length) throw Error("没有可导入的状态。");
    const overlap=keys.filter(n=>Object.hasOwn(p.status_rules,n));
    const apply=()=>{
      if(p!==pack())throw Error("当前卡包已改变，请重新导入。");
      const next={effects:[...p.effects],status_rules:{...p.status_rules}};
      mergeStatuses(next,data);
      remember();
      Object.assign(p,next);
      openEffect(p.effects.findIndex(e=>e.name===keys[0]));
      notify("已导入 "+keys.length+" 个状态到草稿");
    };
    if(overlap.length) confirmDo("覆盖同名状态","将替换状态规则、图标和词条 · "+overlap.join("、"),apply,"确认导入");
    else apply();
  });
}
