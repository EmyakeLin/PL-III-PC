"""Build a native-engine release without editing the previous deployment or its data."""
from pathlib import Path
import hashlib, zipfile, shutil, sys, re, json, base64, subprocess, argparse, tempfile
here=Path(__file__).resolve().parent
root=here.parents[1]
if (root/"entry").is_dir(): root=root.parent
old=root/'.plscript-release/cloud-workbench'
parser=argparse.ArgumentParser()
parser.add_argument("--local",action="store_true",help="Build from the working engine into a fresh private staging directory")
parser.add_argument("--revision",help="Build a committed engine revision into the release directory")
args=parser.parse_args()
if args.revision and args.local:
    parser.error("Choose the isolated working tree or a committed revision")
if args.local:
    staging=root/"PLScript-Bridge/repair/studio/builds"
    staging.mkdir(parents=True,exist_ok=True)
    release=Path(tempfile.mkdtemp(dir=staging,prefix="build-"))
    engine=root/"V1.0.0"
    print("Staging",release,flush=True)
else:
    release=old.parent
    engine=release/"flow-engine"
    from prepare_flow import prepare
    prepare(engine,args.revision)
out=release/"flow-studio"
ide=out/'plscript_ide'
if hashlib.sha256(old.with_name("workbench.zip").read_bytes()).hexdigest()[:10]!="b41833956f":
    raise RuntimeError("Check the active studio release")
shutil.copytree(old,out,dirs_exist_ok=True,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
def write(p,text):
    p.write_text(text,encoding="utf8",newline="\n")
def edit(p,*pairs):
    p=out/p
    t=p.read_text("utf8")
    for a,b in pairs:
        assert a in t,(p,a)
        t=t.replace(a,b)
    write(p,t)
def cut(p,a,b,new):
    p=out/p
    t=p.read_text("utf8")
    start=t.index(a)
    write(p,t[:start]+new+t[t.index(b,start+len(a)):])
for folder in ["models","entry","pipeline","context","player","_packs"]:
    for src in (engine/folder).rglob('*'):
        if not src.is_file() or src.suffix not in ({".json"} if folder=="_packs" else {".py"}): continue
        rel=src.relative_to(engine)
        dest=out/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,dest)
for f in ("game.py","loader.py","gamerule.py","displayer.py"):
    shutil.copy2(engine/f,out/f)
for name in ("contract_bridge.py","workbench.py","community.py","content.py","event_preview.py"):
    shutil.copy2(here/name,ide/name)
if not (engine/"models/costs.py").exists():
    (out/"models/costs.py").unlink(missing_ok=True)
edit("entry/entry.py",('        return cls(owner, trigger_type, trigger, spec["operation"], timing,', '''        operation = spec["operation"]
        if spec.get("studio_stack"):
            from entry.studio_stack import prepare
            operation = prepare(operation, spec["trigger"])
        instance = cls(owner, trigger_type, trigger, operation, timing,'''),
      ('                   reentrant=spec.get("reentrant", False))','''                   reentrant=spec.get("reentrant", False))
        instance.operation=spec["operation"]
        return instance'''))
edit("entry/effects.py",("    if isinstance(operation, Program):",'''    from entry.studio_stack import Native, Guard
    if isinstance(operation, Native):
        return Guard(ctx,entry,operation).run()
    if isinstance(operation, Program):'''))
edit("battle_mcp/hosting.py",("token_hex(19 if self.previous_port","token_hex(21 if self.previous_port"))
edit("player/player.py",("faction = character.faction",'faction = character.data.get("community_pack",character.faction)'),("ally.faction == faction",'ally.data.get("community_pack",ally.faction) == faction'))
edit('entry/program.py',('*, local_scope=None','*, local_scope=None, guard=None'),
 ('                block.append(instruction)\n        return block','''                block.append(instruction)
            if guard is not None:
                block[-1]=guard.wrap(instruction,block[-1],len(block)-1)
        return block'''))
# Change only trusted dispatch. The transport cannot submit native tokens or select a guard.
shutil.copy2(here/"studio_stack.py",out/"entry/studio_stack.py")
cut("plscript_ide/libraries.py",'        from .definitions import check_depth','        db.execute(','''        from .contract_bridge import bind
        for key in runs:
            from .content import read
            bind(dict(operation=dict(plscript="Run "+key,runs=runs)),read(db,pid)["data"]["status_rules"],pid)
''')
edit('plscript_ide/libraries.py',('    pending = [op["plscript"], *runs.values()]','    from .contract_bridge import references\n    pending = [op["plscript"], *runs.values()]'),
 ('''        for step, _, _ in compile_line(pending.pop()).steps:
            if step[0] != "Run":
                continue
            key = step[1]''','''        for key in references(pending.pop()):'''),
 ('any(s[0] == "Run" and s[1] in private for s, _, _ in compile_line(source).steps)','any(k in private for k in references(source))'))
cut("plscript_ide/__main__.py","def toolbox():","def inspect_script(",'''def toolbox():
    from .contract_bridge import language
    return language()


''')
edit("plscript_ide/preview.py",('from entry.plscript.language import EFFECTS','from .contract_bridge import scoped,definitions\nEFFECTS={k:k for k in definitions().status_rules}'),
 ('return definitions.resolve_aliases()','return definitions'),
 ('name+"〔trial〕"','scoped("trial",name)'),('name.removesuffix("〔trial〕")','name.removeprefix(scoped("trial",""))'),
 ('g.status_rules[scoped("trial",name)]=rule','g.status_rules[scoped("trial",name)]=dict(rule,studio_pack="trial")'),
 ('    if spec.get("studio_stack"):\n        count=n("hand",3)','    if community:\n        count=n("hand",3)'),
 ('    entry = Entry.from_spec(owner, spec)','''    from .contract_bridge import bind
    from models.observations import value_type
    if hit is None:
        spec = bind(spec,custom,owner=value_type(owner))
        entry = Entry.from_spec(owner, spec)
    else:
        entry = SimpleNamespace(trigger=None,timing="AFTER")'''),
 ('''                frame = Frame(ctx, entry, entry.compiled_operation, watch)
                frame.run()''','''                from entry.effects import run_effect
                ctx.studio_trace=trace
                run_effect(ctx,entry,entry.compiled_operation)'''),
 ('    if community:\n        from entry.plscript.limits import turn','''    if community and not spec.get("studio_stack"):
        result["usage"]={"steps":len(trace),"actions":sum(t["command"]=="execute" for t in trace)}
    elif community:
        from entry.plscript.limits import turn'''),
 ('    before = snapshot()','''    ctx.hit_modifiers[die]=modifiers
    if op and entry.timing=="BEFORE":
        from models.values import ValueBounds
        fields.update(value_ref=ValueBounds(),modifiers=modifiers,incoming_modifiers=[],reduction_protections=[])
    if op==OpCode.PAY_COST:
        from .contract_bridge import trial_payment
        trial_payment(ctx,c,fields,n("budget",6),n("personal"))
    before = snapshot()'''))
edit("entry/interfaces.py",('        kind, key = self.interface, self.key','''        kind, key = self.interface, self.key
        if self.pack:
            from plscript_ide.contract_bridge import charge
            charge(vm, self, scope)'''))
edit("models/actions.py",('        parts = iter(values)','''        if view.pack:
            from plscript_ide.contract_bridge import constrain
            constrain(self, values, view, vm, receiver)
        parts = iter(values)'''))

edit("plscript_ide/preview.py",
 ('pick=None,custom=None):','pick=None,custom=None,hit=None,hit_mode="full",fixture=None):'),
 ('n(key + "Fatal") if field == "FatalTremor" else 0','n(key + "Fatal") if field == "FatalStagger" and "Fatal" not in custom else 0'),
 ('    custom=custom or {}' ,"""    custom=custom or {}
    fixture=fixture or {}
    g.status_entries.update(fixture.get("status_entries",{}))"""),
 ('    die, opposing = c.get_current_die(g), d.get_current_die(g)',"""    if fixture.get("skill"):
        c=Card(p,dict(fixture["skill"],id="trial"),a)
        c.current_dice_index=fixture["index"]
    if hit is not None:
        c.dice[c.current_dice_index]=hit
    die, opposing = c.get_current_die(g), d.get_current_die(g)"""),
 ('            if spec.get("studio_stack"):','''            if hit is not None:
                ctx.studio_trace=trace
                if not die.is_attack: raise ValueError("请选择进攻骰进行命中试算。")
                from .contract_bridge import run_hit
                run_hit(g,c,die,b,hit_mode)
            elif spec.get("studio_stack"):'''))
# Trial and combat use the same pending frame. Trial supplies only simulated operands.
edit("plscript_ide/preview.py",
 ('    if decision and all(','''    from entry.pls.flow import Resume
    if decision and all('''),
 ('isinstance(o.operation, dict) and "plscript" in o.operation for o in decision.options','isinstance(o.operation, Resume) or isinstance(o.operation, dict) and "plscript" in o.operation for o in decision.options'),
 ('        ctx.stack.append(n("amount", 6))','''        from models.opcodes import OPERANDS
        ctx.stack.extend([None] * max(0,len(OPERANDS[op])-1))
        ctx.stack.append(n("amount", 6))'''),
 ('    with ctx.binding(**fields):\n        ctx.executions.append(EntryExecution(entry))','''    from contextlib import nullcontext
    window=op and entry.timing=="BEFORE" and not spec.get("studio_stack")
    if window:fields.update(opcode_frame=len(ctx.op_stack))
    with (ctx.binding(**fields) if hit is None else nullcontext()), (ctx._pending(op) if window else nullcontext()):
        if hit is None: ctx.executions.append(EntryExecution(entry))'''),
 ('            ctx.executions.pop()','            if hit is None: ctx.executions.pop()'))
edit("plscript_ide/preview.py",
 ('    g.deploy_rosters([[dummy("自己", "self")], [dummy("目标", "target")]])',"""    from .event_preview import Scene
    scene=Scene(spec,initial,hit is not None)
    g.deploy_rosters(scene.rosters(dummy))"""),
 ('        for who in (a,b): who.data','        for who in p.characters+q.characters: who.data'),
 ('        for key, o in [("自身", a), ("目标", b)]:','        for key, o in scene.people:'),
 ('    before = snapshot()',"""    scene.arrange(ctx,entry,a,b,fields,n)
    before = snapshot()
    ctx.studio_trace=trace
    dispatched=scene.dispatch(ctx,entry,fields)"""),
 ('if hit is None: ctx.executions.', 'if hit is None and not dispatched: ctx.executions.'),
 ('            if hit is not None:\n                ctx.studio_trace=trace','            if dispatched:\n                pass\n            elif hit is not None:\n                ctx.studio_trace=trace'),
 ('    notes = []','    notes = scene.report'))
edit("entry/pls/flow.py",
 ('            n = self.todo.pop()', '''            n = self.todo.pop()
            if self.pack:
                from plscript_ide.contract_bridge import control
                control(ctx,self.pack,n if isinstance(n,dict) else {})'''),
 ('                cur.run(ctx)','''                if cur.pack:
                    from plscript_ide.contract_bridge import deliver
                    return deliver(ctx,cur.pack,lambda:cur.run(ctx))
                cur.run(ctx)'''))
edit("entry/scheduling.py",('            execute_program_block(ctx, effect.block)','''            if len(effect.block)==1 and isinstance(effect.block[0],DelayedApplication) and effect.block[0].view.pack:
                from plscript_ide.contract_bridge import deliver
                deliver(ctx,effect.block[0].view.pack,lambda:execute_program_block(ctx,effect.block))
            else:
                execute_program_block(ctx, effect.block)'''))
edit("plscript_ide/libraries.py",
 (r'(^|\|)(\s*Run )([\w-]+)(?=\s|\||$)',r'\x22(?:[^\x22\\]|\\.)*\x22|(^|\|)(\s*Run )([\w-]+)(?=\s|\||$)'),
 ('lambda m, prefix=prefix: m[1] + m[2] + prefix + m[3]', 'lambda m, prefix=prefix: m[0] if m[1] is None else m[1] + m[2] + prefix + m[3]'),
 ('def link(op, book):' ,'def link(op, book, inherited=()):'),
 ('item["then"] = link(item["then"], book)','item["then"] = link(item["then"], book, set(op.get("runs",{})))'),
 ('            if key in runs:', '            if key in runs or key in inherited:'))
extras={"on_status_changed":"状态变化时","on_dice_use":"使用骰子时","before_attack_target":"攻击选定目标前","before_one_sided_attack":"单方面攻击前","BEFORE DAMAGE":"伤害结算前","BEFORE SPEND_STATUS":"消耗状态前","BEFORE RESOLVE_CLASH_SCORE":"拼点点数结算前","BEFORE RESOLVE_RAW_ROLL":"初始掷骰结算前","AFTER ACTIVATE_STATUS":"激活状态后","AFTER RESOLVE_HIT":"命中结算后","BEFORE ACTIVATE_STATUS":"激活状态前","BEFORE DESTROY":"摧毁前","BEFORE FINALIZE_DAMAGE":"最终伤害结算前"}
cut("plscript_ide/workspace.py","TRIGGERS = [","SUBJECTS = ",'''from pipeline.timings import community_entry_triggers
TRIGGERS=list(community_entry_triggers())
''')
cut("plscript_ide/workspace.py",'    if not edit.get("id"):\n        Entry.from_spec', '    return spec if resolve else raw','''    # The caller supplies the pack and attachment type to the native binder.
    if book is None:
        from .contract_bridge import bind
        bind(spec)
''')
edit("plscript_ide/studio.py",
 ('                    return inspect_script(d, doc, community=True, book=book)','''                    raw=d["edit"]
                    catalog,targets=ws.catalog(doc,branches=False)
                    path=raw.get("id") or raw.get("target")
                    if path not in (catalog if raw.get("id") else targets):
                        raise ValueError("请选择有效的词条位置。")
                    if raw.get("id"):
                        old=catalog[path][0]
                        raw.setdefault("trigger",old["trigger"])
                        raw.setdefault("subject",old.get("subject","owner"))
                        raw.setdefault("library",ws.definitions.expose(old["operation"]))
                        raw.setdefault("damage_part",old["operation"].get("damage_part",False))
                        raw["metadata"]=True
                    d["host"]="dice" if "/dice/" in path else "skill" if "/skills/" in path else "passive"
                    d["custom_rules"]=content.read(db,row["pack"])["data"]["status_rules"]
                    return content.trial(d,book)'''))
edit('entry/pls/native.py',('        return {**raw, "operation": native}','        return {**raw, "operation": native, **({"studio_contract": self.pack} if self.pack else {})}'))
edit('entry/entry.py',('        instance.operation=spec["operation"]','        instance.operation=spec["operation"]\n        instance.studio_contract=spec.get("studio_contract")'))
edit('context/context.py',('                item = self.code_stream.popleft()','''                if execution is not None and getattr(execution.entry,"studio_contract",None):
                    from plscript_ide.contract_bridge import checked_step
                    checked_step(self,execution.entry.studio_contract)
                item = self.code_stream.popleft()'''))

(out/"_packs/effects/status_aliases.json").unlink(missing_ok=True)

edit('plscript_ide/preview.py',('"actions":sum(t["command"]=="execute" for t in trace)','"actions":getattr(ctx,"contract_counts",{}).get("trial", SimpleNamespace(counts={"actions":0})).counts["actions"]'),('import random\n','import random\nfrom types import SimpleNamespace\n'))
edit("entry/effects.py",("def run_effect(ctx, entry, operation):",'''def run_effect(ctx, entry, operation):
    if not getattr(entry,"studio_contract",None) or getattr(ctx,"_player_trial",False):
        return execute_entry(ctx,entry,operation)
    try:
        return execute_entry(ctx,entry,operation)
    except (ValueError, ArithmeticError, LookupError, TypeError, AttributeError, RecursionError) as exc:
        import logging
        from plscript_ide.contract_bridge import budget
        counts=budget(ctx,entry.studio_contract).counts
        if counts["errors"] < 4:
            logging.getLogger(__name__).warning("Skipped invalid studio entry at %s: %.160s",entry.trigger,exc)
        counts["errors"]+=1


def execute_entry(ctx, entry, operation):'''))
edit("entry/interfaces.py",('            scope[dest] = checked(receiver, self.result, dest)','''            scope[dest] = checked(receiver, self.result, dest)
            trace=getattr(vm,"studio_trace",None)
            if self.pack and trace and len(trace)<80 and type(receiver) in (int,float,bool,str):
                trace[-1]["values"][dest]=receiver'''))

from draft_build import install
install(here,ide)

# Authoring help comes from the packaged runtime, without writing external guides.
catalog=release/"catalog.json"
subprocess.run([sys.executable,"-B",str(here/"build_catalog.py"),str(out),str(catalog)],check=True,cwd=out)
subprocess.run(["node","--input-type=module","-e",
    "import {assemble} from './build.mjs';import {writeFileSync,readFileSync} from 'node:fs';"
    "const guide=JSON.parse(readFileSync(process.argv[2],'utf8'));"
    "writeFileSync(process.argv[1],assemble({hosted:true,guide}),'utf8');"
    "writeFileSync(process.argv[3],assemble(),'utf8');",
    str(ide/"cloud.html"),str(catalog),str(ide/"offline.html")],check=True,cwd=here.parent)
html=(ide/"cloud.html").read_text('utf8')
rows=json.loads(catalog.read_text('utf8'))
start=html.index("const lib=")+len("const lib=")
lib,n=json.JSONDecoder().raw_decode(html[start:])
lib["ACTIONS"]=[r["keyword"].split()[1] for r in rows if r["keyword"].startswith("Operate ")]
lib["EFFECTS"]={r["keyword"][7:]:r["title"] for r in rows if r["keyword"].startswith("Effect.")}
lib["CMDS"]=sorted(set(lib["CMDS"])|{"Round","Round-Up","Round-Down","Abs","Find","Log","Operate","Spend:Full"})
html=html[:start]+json.dumps(lib,ensure_ascii=False).replace("<",r"\u003c")+html[start+n:]
write(ide/"cloud.html",html)
cloud="plscript_ide/cloud.html"
cut(cloud,'const manual = [],','const cats =', '''const manual = [];
for(const [name,line,trigger] of examples)manual.push({group:"配方", key:name, help:T[trigger]||trigger,line,trigger,subject:"owner"});
for(const item of helperGuide){
 const group=item.keyword.startsWith("Operate ")?"操作":item.keyword.startsWith("Status.")?"对象字段":item.keyword.startsWith("Effect.")?"效果":"语法";
 manual.push({group,key:item.keyword,help:item.title+" · "+item.summary,line:item.example||"",trigger:"",subject:""});
}
''')
cut(cloud,'    ["结束脚本", "Cancel If Val <= 0"]','  ];\n  function appendPipe', '''    ["手牌数","Get @S-P Status.HandCount"],
    ["发布命名事件",'Operate Publish "TurnPulse"'],
    ["命中加伤","Operate AddDamageModifier hit_modifiers, damage_add, 1 -> @T"],
''')
cut(cloud,'  if (cloud && /Stat\\.HandCount','  return errors;', '')
cut(cloud,'  if (!first && /Stat\\.HandCount','\n}', '')
edit(cloud,
 (r'if (!T[examples[i][2]] || /Stat\.HandCount|Effect\.Energy\b/.test(examples[i][1]))','if (!T[examples[i][2]])'),
 (r'if (/Stat\.HandCount|Effect\.Energy\b/.test(line)) throw Error("手牌数和能源扩展只支持离线样稿。");',''),
 (r'(!cloud || (!/Stat\.HandCount|Effect\.Energy\b|样稿扩展/.test([x.line,x.key,x.help].join(" ")) && (!x.trigger || T[x.trigger])))','(!x.trigger || T[x.trigger])'),
 ('Operate Damage.Normal ','Operate Damage '),('Operate Damage.Pierce 1 -> @T','Operate Damage 1, pierce -> @T'),
 ('Set State.HasHit = True -> @C','Set Status.Bool-HasHit = True -> @C'),
 ('Operate Shield 1','Operate Shield normal, 1'),('Operate Shield 2','Operate Shield normal, 2'),
 ('Operate Shield Val-N','Operate Shield normal, Val-N -> @S If Val-N != None'),
 ('Stat.HandCount','Status.HandCount'),('Get @S Stat.HP','Get @S Status.HP'),
 ('Apply Stat.FinalScore + Val -> @C','Operate SkillFinalAdd Val -> @C'),
 ('["amount", "当前结算值"],','["hand", "己方手牌"],\n      ["budget", "付款前公共费用"],\n      ["personal", "付款前个人费用"],\n      ["amount", "当前结算值"],'),
 ('      targetBurn: 7,','      hand: 3,\n      budget: 6,\n      personal: 0,\n      targetBurn: 7,'),
 ('2 * (info.trialEffects.length + 4) + 4','2 * (info.trialEffects.length + 4) + 7'),
 ('if (/%MaxHP/.test(text))','if (/Status\\.Hand(?:Count)?\\b/.test(text)) names.add("hand");\n      if (/%MaxHP/.test(text))'),
 ('max: key === "noTarget" ? 1 : 20','max: key === "noTarget" ? 1 : key === "hand" ? 64 : 20'),
 ('["$self","energy",1,"STATUS"]','["$self","Energy",1,"STATUS"]'),
 ('["$event.target","烧伤",2,"STATUS"]','["$event.target","Burn",2,"STATUS"]'),
 (r'if (!/^[\p{L}_][\p{L}\p{N}_]{0,39}$/u.test(name))','if (!/^[A-Za-z][A-Za-z0-9_]{0,39}$/.test(name))'),
 ('限 40 个汉字、字母、数字或下划线，首位不能是数字。','使用英文字母开头的英文 ID，限 40 个字母、数字或下划线。'))
edit('plscript_ide/studio.html',('<a class="lobby" href="../">','<a class="lobby" href="reference#characters" target="_blank" rel="noopener">角色对照</a>\n        <a class="lobby" href="../">'))


# Keep fixture text consistent with the status IDs registered by this release.
edit(cloud,("Tremor","Stagger"),("Effect.Mark 1","Effect.Energy 1"),
 ("样稿扩展 · 查看原生写法","查看回合开始示例"),
 ("Status.HandCount 和 Effect.Energy 是本地样稿扩展。现有解析器无法直接执行这行。匹配此写法时，导出会把整条操作转成下面的原生栈程序。","Status.HandCount 由原生对象提供。PLScript 可以直接执行这一行，下面列出原生栈写法供对照。"),
 ("下载完整离线工作台","下载旧版离线工作台（语法有差异）"),
 ('if (/%MaxHP/.test(text))','if (/Status\\.(HP|MaxHP|Speed|Shield)\\b/.test(text)) names.add(roles.at(-1)+text.match(/Status\\.(HP|MaxHP|Speed|Shield)\\b/)[1]);\n      if (/%MaxHP/.test(text))'),
 (r'if (/Status\.TurnCount/.test(text))',r'if (/Status\.Turn(?:Number|Count)/.test(text))'))
edit(cloud,('    "BEFORE STATUS": "施加状态前",','    "BEFORE STATUS": "施加状态前",\n'+''.join('    '+json.dumps(k)+': '+json.dumps(v,ensure_ascii=False)+',\n' for k,v in extras.items())))
cut(cloud,'  function local(line) {\n    if (line.includes("Status.HandCount"))','  function spec(e) {','''  function local(line) { return line; }
''')
edit(cloud,('    if (m) operation = program(m);\n    else {','    {'),
     ('if (/\\bStagger/.test(text))','if (/^Operate Stagger\\b/.test(text))'))
# Compute CSP hashes after final assembly, preserving the old non-script restrictions.
# Preserve the current reader and update its searchable, copyable tutorial data.
from archive_lessons import render
template=old.parent/("flow-studio" if args.local else "contract-studio")/"plscript_ide"/"reference.html"
doc=template.read_text("utf8")
if (engine/"_packs_legacy").is_dir():
    doc=render(engine,doc)
marker='id="content">'
head,tail=doc.split(marker,1)
payload,footer=tail.split("</script>",1)
reference=json.loads(payload)
lessons=[row for row in rows if row["keyword"].startswith("@")]
tutorial=[dict(section=11,title=row["keyword"]+" · "+row["title"],sub=row["summary"],
               tags=["事件来源"],extra=row["keyword"],code=row["example"],loc=[],blocks=row["blocks"]) for row in lessons]
reference["entries"]=tutorial+[e for e in reference["entries"] if e.get("extra") not in {r["extra"] for r in tutorial}]
reference["counts"]["11"]=sum(e["section"]==11 for e in reference["entries"])
payload=json.dumps(reference,ensure_ascii=False,separators=(",",":")).replace("<",r"\u003c")
write(ide/"reference.html",head+marker+payload+"</script>"+footer)
for filename in ['cloud.html','reference.html']:
    doc=(ide/filename).read_text(encoding='utf8')
    scripts=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',doc,re.S)
    assert scripts
    hashes=' '.join("'sha256-"+base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()+"'" for s in scripts)
    policy=ide/'http.py'
    text=policy.read_text(encoding="utf8")
    prefix="'"+filename+"': \"default-src 'none'; script-src "
    a=text.index(prefix)+len(prefix)
    write(policy,text[:a]+hashes+text[text.index('; style-src',a):])
    subprocess.run(["node","--check","-"],input=scripts[-1].encode(),check=True)

# Package only release inputs and the isolated regression fixtures. Existing game assets remain in place.
archive=out.parent/"flow.zip"
with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=7) as z:
    base=old.with_name("flow-studio" if args.local else "contract-studio")
    manifest={path.relative_to(base).as_posix():hashlib.sha256(path.read_bytes()).hexdigest()
              for path in base.rglob("*") if path.is_file() and path.suffix in {".py",".html",".js",".json",".md"} and path.relative_to(base).parts[0] in {"models","entry","context","player","pipeline","battle_mcp","_packs","plscript_ide","docs","game.py","loader.py","gamerule.py"}}
    z.writestr("base.json",json.dumps(manifest))
    for path in sorted(out.rglob("*")):
        rel=path.relative_to(out)
        if not path.is_file() or "__pycache__" in rel.parts or path.suffix not in {".py",".html",".js",".json",".md"}: continue
        if (base/rel).is_file() and (base/rel).read_bytes().replace(b"\r\n",b"\n")==path.read_bytes().replace(b"\r\n",b"\n"):continue
        if manifest.get(rel.as_posix())==hashlib.sha256(path.read_bytes()).hexdigest():continue
        if rel.as_posix() in {"docs/PLScript.md","docs/PLScript-Studio.md"}:
            z.write(path,rel.as_posix())
            continue
        if rel.parts[0] not in {"models","context","entry","pipeline","player","_packs","plscript_ide","battle_mcp","game.py","loader.py","gamerule.py","displayer.py"}:continue
        if rel.as_posix()=="plscript_ide/stack.html": continue
        z.write(path,rel.as_posix())
    for name in ("test_workbench.py","test_native.py","test_content.py","verify_contract.py","test_drafts.py","test_sources.py"):
        txt=(here/name).read_text("utf8").replace("cloud-workbench","flow-studio").replace("Operate Shield 2","Operate Shield normal, 2").replace("Shield Val","Shield normal, Val").replace('"Ember〔"+pid+"〕"','"Pack"+pid+"_Ember"').replace("Ember〔{pid}〕","Pack{pid}_Ember").replace('"energy"','"Energy"')
        z.writestr("verification/"+name,txt)
print("Archive",archive.stat().st_size,hashlib.sha256(archive.read_bytes()).hexdigest())
