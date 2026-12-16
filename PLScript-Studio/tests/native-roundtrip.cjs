// Exercise functions from the assembled application, with no browser, network or account.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const stage = path.resolve(process.argv[2]);
const studio = path.join(stage,"flow-studio");
const fixtures = path.join(__dirname,"fixtures");
const read = p => fs.readFileSync(p,"utf8").replace(/^\ufeff/,"");
const json = p => JSON.parse(read(p));
const doc = read(path.join(studio,"plscript_ide/cloud.html"));
const audit = json(path.join(fixtures,"entries.json")).filter(x=>x.script);
const candidates = json(path.join(fixtures,"audit.json")).items.filter(x=>x.classification==="A");
const slice = (a,b) => {
  const i = doc.indexOf(a), j = doc.indexOf(b,i+1);
  assert(i>=0 && j>i, a);
  return doc.slice(i,j);
};
const factory = Function("id","cloud", [
  '"use strict";const T={},snap=structuredClone,clamp=(x,low,high)=>Math.max(low,Math.min(high,x)),ScriptLimits={length:8192,steps:256};',
  'const rankIds=["NORMAL","ELITE","BOSS","EMPOWERED_BOSS","EXTREME"],sizes=[3,5,7,11,15];',
  slice("const hash = () =>","function sample()"),
  slice("function parseJSON(s)","function checkSvg("),
  slice("function stackBuffer(raw)","const exampleStack="),
  slice("function segments(s)","function description(e)"),
  slice("function toGame(p = pack())","function zip(files)"),
  slice("function markDie(d)","function refreshDice()"),
  slice("function operation(line, source = {})","function language()"),
  slice("function setLine(e, line)","function focusCode("),
  'let p=makePack("Sample"),sel={d:0,e:0};p.effects=[];p.actors.push({...char("Test"),id});',
  'const actor=()=>p.actors[0],pack=()=>p,place=()=>actor().pages[1].dice[0],current=()=>place().entries[sel.e];',
  'const confirmDo=(a,b,fn)=>fn(), remember=()=>{},render=()=>{},toMain=()=>{},helperSync=()=>{},closeAll=()=>{},defaultTime=()=>"on_dice_hit";',
  'const handPattern=/^never$/,description=e=>e.desc;',
  'return {pack,place,current,entry,movePrintedPart,fromSpec,fromSkill,damage,entrySpec,dieSpec,splitDamage,printedEntries,serialize,backup,savePart,editLine,toGame};',
].join("\n"));
const f = factory("test",true);
const local = factory("local",false);
for (const r of audit) {
  const raw=structuredClone(r.new);
  assert.deepEqual(f.entrySpec(f.fromSpec(raw)),r.new,r.id+r.path);
}
for (const r of candidates) {
  const raw={...r.entry,operation:r.operation};
  assert.deepEqual(f.entrySpec(f.fromSpec(structuredClone(raw))),raw,"candidate "+r.number);
}
assert.equal(f.entry("Operate Damage 2 -> @T").damage_part,false);
assert.equal(f.entry('Operate Publish "Operate Damage"').damage_part,false);
assert.equal(f.damage({kind:"物理",n:3}),"3");
assert.equal(f.damage({kind:"穿甲",n:2}),"2 穿甲");
assert.equal(f.damage({kind:"超穿甲",n:2,aoe:true}),"群体 2 超穿甲");
f.editLine("Operate Damage 2 -> @T");
assert.equal(f.current().damage_part,false);
const old={trigger:"on_dice_hit",description:"Old",operation:{op:"damage",amount:1},when:[{left:1,op:"eq",right:1}],extra:"keep"};
f.place().entries[0]=f.fromSpec(old);
f.editLine("Operate Damage 2 -> @T");
assert.equal(f.current().damage_part,false);
assert.deepEqual(f.entrySpec(f.current()).when,old.when);
assert.equal(f.entrySpec(f.current()).extra,"keep");
const extra={trigger:"on_dice_hit",description:"Bonus",operation:{plscript:"Operate Damage 2 -> @T"}};
const tagged={...extra,operation:{...extra.operation,damage_part:true},damage_part:{amount:2,grade:"pierce",aoe:true}};
const legacy={...extra,operation:{...extra.operation,damage_part:true}};
const stack={trigger:"on_dice_hit",description:"Native",operation:{op:"program",code:["$self","normal",1,"SHIELD"]}};
const raw={type:"slash",level:3,entries:[extra,"3",stack,"1 穿甲","2超穿甲","群体 2",tagged,legacy,"1 光点","1 真实"]};
const die=f.fromSkill({dice:[raw]},false).dice[0];
assert.equal(die.parts.length,6);
assert.equal(die.entries.length,4);
assert.deepEqual(f.dieSpec(die),raw);
die.parts[0].kind="穿甲"; f.savePart(die.parts[0]);assert.equal(f.dieSpec(die).entries[1],"3 穿甲");
const rearrange=f.fromSkill({dice:[{type:"slash",level:1,entries:["1","2",extra,"3"]}]},false).dice[0];
f.movePrintedPart(rearrange,0,3);
assert.deepEqual(f.dieSpec(rearrange).entries,["2",extra,"3","1"]);
f.movePrintedPart(rearrange,2,2);
assert.deepEqual(f.dieSpec(rearrange).entries,["2",extra,"1","3"]);
const oldDraft={entries:[f.fromSpec(extra)],parts:[{n:2,kind:"物理",at:1,script:f.fromSpec(legacy)}]};
f.splitDamage(oldDraft);
assert.deepEqual(f.dieSpec(oldDraft).entries,[extra,legacy]);
const exported={...raw,printed_text:"原始骰面",arbitrary:{value:1}};
local.pack().actors[0].pages[1]=local.fromSkill({id:"s",name:"Skill",cost:1,dice:[exported],forms:{other:{}}},false);
assert.deepEqual(local.toGame().characters[0].skills[0].dice[0],exported);
assert.deepEqual(local.toGame().characters[0].skills[0].forms,{other:{}});
let people=0,skills=0,dice=0,entries=0;
for (const file of fs.readdirSync(path.join(studio,"_packs")).filter(x=>x.endsWith("_plscript.json"))) {
  const data=json(path.join(studio,"_packs",file));
  for (const c of data.characters) {
    const check=factory(c.id,true), {skills:cards,passive_skills:passives,rank,max_hp,...base}=c;
    check.pack().actors[0]={...base,hp:max_hp,rank:["NORMAL","ELITE","BOSS","EMPOWERED_BOSS","EXTREME"].indexOf(rank),
      pages:[...passives.map(s=>check.fromSkill(s,true)),...cards.map(s=>check.fromSkill(s,false))]};
    const out=check.serialize();
    function compare(before,after){
      for(const key of Object.keys(before)) assert.deepEqual(after[key],before[key],c.id+" "+key);
    }
    for(const key of ["passive_skills","skills"]) c[key].forEach((s,i)=>{
      const copy=out[key][i];
      compare(s,copy);
      if(key==="skills") skills++;
      for (const d of s.dice||[]) {dice++;entries+=d.entries?.length||0;}
    });
    for(const key of Object.keys(base))assert.deepEqual(out[key],base[key],key);
    people++;
  }
}
const draft=factory("test",true);
draft.place().parts.push({n:3,kind:"物理",at:0});
draft.place().entries.push({...draft.entry("Operate Damage 2 -> @T"),desc:"Bonus"});
const mixed=draft.serialize().skills[0].dice[0];
assert.deepEqual(mixed.entries[0],"3");
assert(!mixed.entries[1].operation.damage_part);
const repeat=f.fromSkill({dice:[mixed]},false).dice[0];
assert.deepEqual(f.dieSpec(repeat),mixed);
const stats={audited:audit.length,outer:audit.filter(r=>r.envelope.length).length,candidates:candidates.length,
  candidateOuter:candidates.filter(r=>Object.keys(r.entry).some(k=>!["operation","description","subject","trigger"].includes(k))).length,
  people,skills,dice,entries,mixed,stack,tagged,legacy};
fs.writeFileSync(path.join(stage,"serializer.json"),JSON.stringify(stats,null,2));
console.log(JSON.stringify(stats));
