// One entry owns both author buffers. Only the selected operation enters a battle.
function entryMode(e,addr="main") {
  if(!cloud || (e?.native&&!e.stack)) return "";
  const pick=(key,label,on)=>btn(key+":"+addr,label,"flat minor"+(on?" picked":""),"",'aria-pressed="'+on+'"');
  return '<div class="langStrip" role="group" aria-label="词条语言">'+
    pick("usePipes","PLScript",!e?.stack)+pick("useStack","原生栈",!!e?.stack)+'</div>'+
    btn("helper:"+addr,ic("help")+(addr==="main"?"Helper":""),"flat minor helperBtn","PLScript Helper · Ctrl I");
}
function switchLanguage(addr,stack) {
  const e=getE(addr);
  if (!!e?.stack===stack || (e?.native&&!e.stack)) return;
  if (addr!=="main" && e!==current()) return;
  remember();
  if(!e)newRule(defaultTime());
  const row=current();
  row.stack=stack;
  row.native=stack;
  row.stackText??="";
  if(sel.d>=0)markDie(place());
  batchChoice.delete(row);
  render(true);
}
function stackBuffer(raw) {
  if (!cloud || raw?.operation?.op!=="program")return null;
  const op=raw.operation;
  let alt={};
  if(raw.studio_other) {
    try {alt=parseJSON(raw.studio_other);} catch {}
  }
  return {stack:true,native:true,stackText:JSON.stringify(op.code),line:typeof alt?.line==="string"?alt.line:"",
    subject:raw.subject||"owner",trigger:raw.trigger,desc:raw.description||"",damage_part:!!op.damage_part,
    rawStack:op,raw:{...raw,operation:{...(Object.hasOwn(op,"damage_part")?{damage_part:op.damage_part}:{}),
      ...(alt?.runs?{runs:alt.runs}:{}),...(alt?.choices?{choices:alt.choices}:{})}}};
}
function readStack(e) {
  if (!e.stackText?.trim()) return [];
  let payload;
  try {payload=JSON.parse(e.stackText);}
  catch (err) {
    const offset=err.message.match(/position (\d+)/)?.[1];
    throw Error("请检查指令数组中的引号、逗号和方括号。"+(offset ? "出错位置约在第 "+(1+Number(offset))+" 字符。":""));
  }
  if(!Array.isArray(payload)&&payload?.op==="program"&&Object.keys(payload).every(k=>k==="op"||k==="code"))payload=payload.code;
  if(!Array.isArray(payload))throw Error("请填入 code 数组。触发时机和主体由词条设置。");
  return payload;
}
function stackSpec(e) {
  const {runs,choices}=e.raw?.operation||{};
  const body={operation:{...e.rawStack,op:"program",code:readStack(e)}};
  if (e.damage_part || Object.hasOwn(e.rawStack || {},"damage_part")) body.operation.damage_part=!!e.damage_part;
  if(e.line||Object.keys(runs||{}).length||Object.keys(choices||{}).length)
    body.studio_other=JSON.stringify({line:e.line,runs,choices});
  else if (e.raw?.studio_other && e.rawStack && !e.raw.studio_other.trim().startsWith("{")) body.studio_other=e.raw.studio_other;
  return body;
}
const exampleStack='["$self", "normal", 2, "SHIELD"]';
function stackPanel(e,addr="main") {
  return '<section class="stackPanel" data-stack-panel="'+esc(addr)+'">'+
    '<div class="stackTools"><b>指令数组</b><span class="grow"></span>'+
    btn("stackSample:"+addr,"示例","flat minor","插入护盾示例")+
    btn("stackFormat:"+addr,"整理","flat minor","整理指令数组")+
    btn("stackGuide","教程"+ic("right"),"flat minor")+
    btn("stackCheck:"+addr,"检查","outline minor")+
    btn("stackRun:"+addr,"试算","primary minor","试算当前原生词条 · Ctrl Enter")+'</div>'+
    '<textarea class="stackInput" data-stack="'+esc(addr)+'" autocomplete="off" spellcheck="false" maxlength="16384" rows="3" aria-label="原生栈指令数组" placeholder="'+esc(exampleStack)+'">'+esc(e.stackText)+'</textarea>'+
    '<details class="stackConditions"><summary>试算条件</summary><div class="stackFields"></div></details>'+
    '<div class="stackOutput" aria-live="polite"></div></section>';
}
function fitStack(x){
  x.style.height="auto";
  x.style.height=Math.min(Math.max(x.scrollHeight+2,88),Math.max(192,innerHeight*.46))+"px";
}
function stackFields(host,e) {
  const box=q(".stackFields",host);
  const values=stackSettings(e);
  const next={hand:"己方手牌 · 0 至 64",turn:"回合",amount:"当前结算值",selfHP:"自身生命",targetHP:"目标生命"};
  for(const [k,title] of Object.entries(cloud.info.effects))
    if(e.stackText.includes(k)||e.stackText.includes(title)) {
      next["self"+k]="自身"+title;
      next["target"+k]="目标"+title;
    }
  box.innerHTML=Object.entries(next).map(([k,label])=>'<label>'+esc(label)+'<input class="field" inputmode="numeric" maxlength="3" data-stack-field="'+esc(k)+'" value="'+esc(values[k]??0)+'"></label>').join("");
}
const stackInputs=new WeakMap();
function stackSettings(e) {
  if(!stackInputs.has(e))stackInputs.set(e,{hand:3,turn:1,amount:6,selfHP:75,targetHP:75});
  return stackInputs.get(e);
}
function showCalculation(res) {
  const rows=res.rows||[], steps=res.trace||[];
  return '<div class="calcChange">'+(rows.length ? rows.map(([k,a,b])=>'<div>'+esc(k)+' <span>'+esc(a)+'</span> → <b>'+esc(b)+'</b></div>').join(""):"本次试算没有数值变化。")+'</div>'+
    (res.notes||[]).map(t=>'<p>'+esc(t)+'</p>').join("")+
    (steps.length?'<details class="traceList"><summary>逐步查看 · '+steps.length+'</summary>'+
      steps.map((s,i)=>'<div class="traceRow"><span>'+ (i+1)+'</span><code>'+esc(s.command)+'</code><code>'+
        esc(s.stack ? (s.depth>s.stack.length?"… ":"")+JSON.stringify(s.stack) : Object.entries(s.values||{}).map(([k,v])=>k+" = "+v).join("　")|| (s.ran?"已执行":"跳过"))+
      '</code></div>').join("")+'</details>':"");
}
function trialFor(e,command) {
  if(!e)throw Error("请先写一条词条。");
  const stack=e.stack;
  const inline=stack?{trigger:e.trigger,subject:e.subject,desc:e.desc,damage_part:!!e.damage_part,program:readStack(e)}:inlineSnapshot().entries[0];
  return cloud.trial(command,inline,{inputs:stack?stackSettings(e):helperInputs()});
}
function stackChanged(x) {
  const addr=x.dataset.stack,e=getE(addr);
  if(!e?.stack)return;
  remember("stack:"+here());
  e.stackText=x.value;
  if(sel.d>=0)markDie(place());
  const panel=x.closest(".stackPanel");
  q(".stackOutput",panel).replaceChildren();
  if(q("details",panel).open)stackFields(panel,e);
  fitStack(x);
  helperSync(true);
}
async function stackAction(kind,addr,el){
  if(kind==="usePipes"||kind==="useStack")return switchLanguage(addr,kind==="useStack");
  if(kind==="helper")return toggleHelper(el);
  const panel=el.closest(".stackPanel"),e=getE(addr);
  if(!e?.stack||!panel||current()!==e)return;
  const field=q("[data-stack]",panel),out=q(".stackOutput",panel);
  try{
    if(kind==="stackFormat"||kind==="stackSample"){
      if(kind==="stackSample" && field.value.trim() && field.value.trim()!=="[]"){
        return sheet("示例 · 自身获得 2 点普通护盾",textBlock(exampleStack)+note("依次压入自身、护盾类型和数量。SHIELD 取出这三项，执行完毕后栈为空。"));
      }
      field.value=kind==="stackSample"?exampleStack:JSON.stringify(readStack(e),null,2);
      stackChanged(field);
      field.focus({preventScroll:true});
      return;
    }
    const revision=Symbol();
    out.request=revision;
    const signature=JSON.stringify([e,stackSettings(e)]);
    out.textContent=kind==="stackRun"?"正在试算…":"正在检查…";
    const result=await trialFor(e,kind==="stackRun"?"run":"check");
    if(!out.isConnected||out.request!==revision||signature!==JSON.stringify([e,stackSettings(e)]))return;
    out.innerHTML=kind==="stackRun"?showCalculation(result):"通过检查 · "+result.steps+" 步";
  }catch(err){out.textContent=err.message;}
}
const stackButtons=new Set(["usePipes","useStack","helper","stackFormat","stackSample","stackCheck","stackRun"]);
document.addEventListener("input",ev=>{
  const field=ev.target;
  if(field.dataset.stack)return stackChanged(field);
  if(field.dataset.stackField){
    const panel=field.closest(".stackPanel"),e=getE(panel.dataset.stackPanel);
    const values=stackSettings(e),k=field.dataset.stackField;
    if(!/^\d{0,3}$/.test(field.value))field.value=values[k]??0;
    else values[k]=+field.value;
    q(".stackOutput",panel).replaceChildren();
    helperSync(true);
  }
});
document.addEventListener("toggle",ev=>{
  if(ev.target.matches?.(".stackConditions[open]")){
    const panel=ev.target.closest(".stackPanel");
    stackFields(panel,getE(panel.dataset.stackPanel));
  }
},true);
