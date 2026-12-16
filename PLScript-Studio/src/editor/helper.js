// A modeless local reference. Opening or searching it never starts a request.
let helperOwner, helperFocus, helperIndex, helperRequest=0, helperLocation="";
const lookupLabels={
  STATUS:"施加状态",SPEND_STATUS:"消耗状态",SHIELD:"获得护盾",HEAL:"回复生命",DRAW:"抽牌",DAMAGE:"造成伤害",
  REAL_DAMAGE:"真实伤害",LIGHTCORE_DAMAGE:"光点伤害",LOSE_HP:"失去生命",ZONE_CARDS:"读取牌区",SIZE:"取数量",
  STATUS_COUNT:"读取层数",SHIELD_COUNT:"读取护盾",WHEN:"条件成立时执行",IF_ELSE:"条件分支",FILTER:"筛选列表",
  EACH:"逐项执行",MAP:"逐项计算",STORE:"写入局部变量",LOOKUP:"查询值",DUP:"复制栈顶",POP:"移除栈顶",
  SWAP:"交换栈顶两项",GE:"大于等于",GT:"大于",LE:"小于等于",LT:"小于",EQ:"相等",ADD:"相加",SUB:"相减",
  MUL:"相乘",DIVIDE:"相除",FLOOR_DIV:"向下整除",REPEAT_WHILE:"有限循环",SET_TURN_STATE:"设置回合状态"
};
function helperInputs(){
  const area=$("inlineArea");
  return area&&(variant==="C"||area.closest("[data-loc]")?.dataset.loc===here()) ? currentEditor?.trialInputs()||{} : {};
}
function helperEntries(){
  const normalize=q=>q.toLowerCase().trim();
  function record(x){
    const parts=globalThis.pinyinPro.pinyin(x.title||"",{toneType:"none",type:"array",nonZh:"removed"});
    return {...x,keys:[x.keyword,x.title,...(x.aliases||[]),parts.join(""),parts.map(w=>w[0]).join("")].filter(Boolean).map(normalize)};
  }
  if(!helperIndex){
    const words=Object.entries(cloud.info.stackWords||{}).map(([keyword,args])=>record({
      keyword,title:lookupLabels[keyword]||keyword,stack:true,summary:"从左到右压入操作数，最后执行指令。",
      forms:[["从栈底到栈顶",args.concat(keyword).join(" ")]],
      example:{SHIELD:exampleStack,STATUS:'["$event.target","烧伤",2,"STATUS"]',DRAW:'["$player",1,"DRAW"]',
        WHEN:'["$player","hand","ZONE_CARDS","SIZE",3,"GE",["$self","energy",1,"STATUS"],"WHEN"]'}[keyword]
    }));
    helperIndex=[...words,...helperGuide.map(record)];
  }
  const custom=Object.entries(pack().status_rules).map(([n,v])=>record({
    keyword:"Effect."+n,title:n,summary:v.description||"本卡包的状态效果",example:"Apply Effect."+n+" +1 -> @S",
    facts:[["层数上限",v.cap||"未设上限"],["回合结束",v.turn_end?"清空":"保留"]]}));
  return [...custom,...helperIndex];
}
function helperSearch(){
  const panel=$("plsHelper");
  if(!panel||panel.hidden)return;
  const term=$("helperQuery").value.trim().toLowerCase(), e=current(), stack=!!e?.stack;
  const source=stack?e.stackText:e?.line||"";
  const nearby=stack?Array.from(source.matchAll(/"([A-Z][A-Z_]*)"/g),m=>m[1]):segments(source).map(s=>(typeof s==="string"?s:s.text||"").trim().split(" ")[0]);
  const ranks=helperEntries().map(item=>{
    let rank=term?Math.min(...item.keys.map(key=>key===term?0:key.startsWith(term)?3:key.includes(term)?5:10)):
      nearby.includes(item.keyword)?0:(!stack&&["Get","Apply","If"].includes(item.keyword))||(stack&&["SHIELD","STATUS","WHEN"].includes(item.keyword))?3:10;
    if(rank===10&&term&&item.summary?.toLowerCase().includes(term))rank=7;
    return [item,rank+(!!item.stack===stack?0:1)];
  }).filter(x=>x[1]<10).sort((a,b)=>a[1]-b[1]);
  const body=$("helperResults");
  body.innerHTML=ranks.length?ranks.slice(0,24).map(([item],i)=>
    '<details class="helperItem" '+(!i?"open":"")+'><summary><b>'+esc(item.keyword)+'</b> '+
    esc(item.title===item.keyword?"":item.title)+'<small>'+(item.stack?"原生栈":"PLScript")+'</small></summary>'+
    '<p>'+esc(item.summary)+'</p>'+
    (item.forms||[]).map(([label,form])=>'<div>'+esc(label)+'<code>'+esc(form)+'</code></div>').join("")+
    (item.facts||[]).map(([k,v])=>'<p><b>'+esc(k)+'</b> '+esc(v)+'</p>').join("")+
    (typeof item.example==="string"&&item.example?'<button type="button" data-example="'+esc(item.example)+'" title="复制示例"><code>'+esc(item.example)+'</code>'+ic("copy")+'</button>':"")+
    '</details>').join(""):note("未查到已登记写法。可试命令、效果名或触发时机。");
  icons(body);
  body.scrollTop=0;
}
function helperSync(edited=false) {
  const panel=$("plsHelper");
  if(!panel||panel.hidden)return;
  const e=current(),key=here()+"|"+(e?.stack?"stack":"pls")+"|"+e?.trigger+"|"+e?.subject;
  if(!edited&&e===helperOwner&&helperLocation===key)return;
  helperRequest++;
  $("helperCalc").replaceChildren();
  if(!edited||key!==helperLocation||helperOwner!==e){
    helperOwner=e;
    helperLocation=key;
    $("helperContext").textContent=[skillNow()?.name,sel.d>=0?"第 "+(sel.d+1)+" 骰":"",e?T[e.trigger]:"未选词条",e?(e.stack?"原生栈":"PLScript"):""].filter(Boolean).join(" · ");
    $("helperTest").disabled=!e;
    $("helperCheck").disabled=!e;
    helperSearch();
  }
}
function closeHelper(){
  $("plsHelper").hidden=true;
  helperRequest++;
  if(helperFocus?.isConnected)helperFocus.focus({preventScroll:true});
}
async function helperTrial(command){
  const output=$("helperCalc"),e=current();
  if(!e||e!==helperOwner)return helperSync();
  const ticket=++helperRequest;
  output.textContent=command==="run"?"正在试算…":"正在检查…";
  try{
    const result=await trialFor(e,command);
    if(ticket!==helperRequest||e!==current())return;
    output.innerHTML=command==="run"?showCalculation(result):"通过检查 · "+(Array.isArray(result.steps)?result.steps.length:result.steps)+" 步";
  }catch(err){if(ticket===helperRequest)output.textContent=err.message;}
}
function toggleHelper(el){
  let panel=$("plsHelper");
  if(panel&&!panel.hidden){closeHelper();return;}
  const src=embeddedRoot?.activeElement||document.activeElement;
  const selection=src?.value?.slice(src.selectionStart,src.selectionEnd).trim();
  helperFocus=src?.matches("textarea,input")?src:el;
  if(!panel){
    panel=document.createElement("aside");
    panel.id="plsHelper";
    panel.setAttribute("aria-label","PLScript Helper");
    panel.innerHTML='<div class="helperHead"><b>PLScript Helper</b><button type="button" aria-label="关闭助手" class="tool flat">'+ic("close")+'</button></div>'+
       '<div id="helperContext"></div><div class="helperQuery"><input id="helperQuery" class="field" placeholder="查命令、效果、触发时机或拼音" autocomplete="off" aria-label="查语法"></div>'+
       '<div class="helperActions"><button id="helperCheck" class="outline minor">检查当前词条</button><button id="helperTest" class="primary minor">试算</button></div>'+
       '<div id="helperCalc" aria-live="polite"></div><div id="helperResults"></div>';
    $("page").append(panel);
    icons(panel);
    q(".helperHead button",panel).onclick=closeHelper;
    $("helperQuery").oninput=helperSearch;
    panel.addEventListener("pointerdown",ev=>ev.stopPropagation());
    $("helperCheck").onclick=()=>helperTrial("check");
    $("helperTest").onclick=()=>helperTrial("run");
    $("helperResults").onclick=ev=>{const b=ev.target.closest("[data-example]");if(b)copyText(b.dataset.example);};
    const handle=q(".helperHead",panel);
    const move=(left,top)=>{
      panel.style.inset=clamp(top,8,innerHeight-panel.offsetHeight-8)+"px auto auto "+clamp(left,8,innerWidth-panel.offsetWidth-8)+"px";
    };
    handle.onpointerdown=ev=>{
      if(ev.target.closest("button")||ev.button!==0)return;
      const rect=panel.getBoundingClientRect(),dx=ev.clientX-rect.left,dy=ev.clientY-rect.top;
      handle.setPointerCapture(ev.pointerId);
      handle.onpointermove=next=>move(next.clientX-dx,next.clientY-dy);
      handle.onlostpointercapture=()=>handle.onpointermove=null;
    };
    window.addEventListener("resize",()=>{if(panel.style.inset&&!panel.hidden)move(panel.offsetLeft,panel.offsetTop);});
  }
  panel.hidden=false;
  helperLocation="";
  $("helperQuery").value=selection?.length<=64?selection:"";
  helperSync();
  $("helperQuery").focus({preventScroll:true});
  $("helperQuery").select();
}
document.addEventListener("keydown",ev=>{
  if(!cloud?.loaded||ev.isComposing||!$("overlay").hidden||!$("pop").hidden)return;
  const key=ev.key.toLowerCase();
  if((ev.ctrlKey||ev.metaKey)&&key==="i"){
    ev.preventDefault();ev.stopImmediatePropagation();toggleHelper(ev.target);
  }else if(key==="escape"&&$("plsHelper")&&!$("plsHelper").hidden){
    ev.preventDefault();ev.stopImmediatePropagation();closeHelper();
  }else if(ev.target.closest?.("#plsHelper")&&!(ev.ctrlKey||ev.metaKey))ev.stopImmediatePropagation();
},true);
