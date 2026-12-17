"""Offline regression against a staged build. Does not use a portal or a persistent account."""
from copy import deepcopy
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
FIXTURES = HERE.parent / "tests" / "fixtures"
STAGE = Path(sys.argv[1]).resolve()
APP = STAGE / "flow-studio"
assert (APP / "plscript_ide" / "cloud.html").is_file()
sys.path.insert(0, str(APP))
from plscript_ide import community, content, contract_bridge as bridge, libraries, workbench, workspace
from plscript_ide.studio import Studio, sha
from pipeline.timings import community_entry_triggers, entry_triggers, wait_headers
from displayer import _split_die_entries
from loader import load_characters_from_packs
from models.card import Card
from models.opcode import OpCode
from game import Game
from player.player import Player
from unittest.mock import patch


def load(file):
    return json.loads(file.read_text("utf-8-sig"))


def rejected(fn, label=""):
    try:
        fn()
    except ValueError as exc:
        if label:
            assert label in str(exc), (label,str(exc))
        return
    raise AssertionError("Expected rejection "+label)


def rule(line, **other):
    return dict(trigger="on_dice_hit",description="Bonus",subject="owner",operation={"plscript":line},**other)


def contracts():
    old=FIXTURES
    scripts=[r for r in load(old/"entries.json") if r["script"]]
    old_triggers=set(load(old/"flow-studio.json")["triggers"])
    previously_blocked=[r for r in scripts if r["new"]["trigger"] not in old_triggers]
    assert len(previously_blocked)==15
    assert set(workspace.TRIGGERS)==set(community_entry_triggers()) < set(entry_triggers())
    assert old_triggers <= set(workspace.TRIGGERS)
    for k in ("BEFORE ENTRY","BEFORE APPLY_DAMAGE","AFTER ENTRY","on_unknown_stage"):
        rejected(lambda:community.validate_entry(dict(rule("Operate Draw 1"),trigger=k)))
    for name in ("Apply Effect.NoSuch999 +1 -> @S","Before Dice.NoSuchStage: | Operate Draw 1",
                 "Operate CancelOp","Apply Effect.能源 +1 -> @S",
                 "Check False | True: | Set Val2 = 1 | Check-End | Val2 + 1",
                 "Set Val1 = 1 If False | Apply Effect.Burn +Val1 -> @T",
                 "Loop [0] -> Val1 | Set Val2 = 1 | Loop-End | Apply Effect.Burn +Val2 -> @T"):
        rejected(lambda:community.validate_entry(rule(name)))
        rejected(lambda:bridge.bind(rule(name),check_only=True))
    for key in set(wait_headers())-set(wait_headers(community=True)):
        rejected(lambda:community.validate_entry(rule(key+": | Operate Draw 1")))
    raw=load(FIXTURES/"audit.json")["items"]
    candidates=[dict(r["entry"],operation=r["operation"]) for r in raw if r["classification"]=="A"]
    report={}
    for title,records in [("scripts",[r["new"] for r in scripts]),("candidates",candidates)]:
        permitted=0
        errors={}
        for spec in records:
            community.validate_entry(spec)
            try:
                workbench.entries(dict(entries=[spec]))
                permitted+=1
            except ValueError as exc:
                errors[str(exc)]=errors.get(str(exc),0)+1
            assert workbench.entries(dict(entries=[spec]),dict(entries=[spec]))[0]["operation"]==spec["operation"]
        report[title]={"validated":len(records),"no_prior_source":permitted,"restricted":errors}
    report.update(discovered=len(entry_triggers()),community=len(community_entry_triggers()),
                  previously_blocked=len(previously_blocked))
    return report


def scoped_records():
    from entry.predicates import compile_value
    from models.observations import memory_key
    from types import SimpleNamespace
    audit=load(FIXTURES/"entries.json")
    records=[r for r in audit if isinstance(r["new"],dict) and "plscript//" in str(r["new"].get("when"))]
    order=("Character","Card")
    raw=[r["new"] for host in order for r in records if r["host"]==host]
    assert len(raw)==6
    for spec in raw:
        rejected(lambda:workbench.entries({"entries":[spec]}),"when")
    source=deepcopy(raw)
    actor={}
    for host,where in zip(order,("passive_skills","skills")):
        actor[where]=[dict(name="Trusted conditions",entries=[r["new"] for r in records if r["host"]==host])]
    packed=json.loads(content.package("TestPack","Test",[actor],content.EMPTY).data)
    cooked=[e for where in actor for e in packed["characters"][0][where][0]["entries"]]
    seen=[]
    for original,scoped in zip(raw,cooked,strict=True):
        for before,after in zip(original["when"],scoped["when"],strict=True):
            left = before["left"]
            if not isinstance(left,dict) or not left.get("key","").startswith("plscript//"):
                assert before==after
                continue
            key=left["key"].split("/")[-1]
            field=left["field"].rsplit(".",1)[-1]
            owner=SimpleNamespace()
            card=SimpleNamespace()
            event={"card":card}
            target=card if field=="use_state" else owner
            mapping={memory_key(key,None):11,memory_key(key,"TestPack"):22,memory_key(key,"Other"):33}
            setattr(target,field,mapping)
            assert compile_value(left).read(owner,event)==11
            assert compile_value(after["left"]).read(owner,event)==22
            seen.append([field,key,"native" if "op" in original["operation"] else "PLScript"])
    assert len(seen)==6 and raw==source
    rejected(lambda:bridge.scoped_conditions({"when":[{"field":"$self.turn_state","key":"plscript/Other/Val-Hits"}]},"TestPack"))
    return seen


def setup(where):
    studio=Studio(where/"fixture.db")
    with studio.connect(True) as db:
        for user in (1,2):
            db.execute("INSERT INTO accounts VALUES(?,?,?,?,?)",(user,"User"+str(user),b"",b"",2))
            db.execute("INSERT INTO sessions VALUES(?,?,?)",(sha(str(user)),user,int(time.time())+3600))
    def api(command,who=1,**data):
        return studio.api(str(who),dict(command=command,**data))
    return studio,api


def trial(api,cid,digest,die,mode):
    d=api("run",pack=cid,digest=digest,host="dice",edit={"hit":die,"mode":mode},inputs={})
    return {name:after-before for name,before,after in d["rows"] if type(before) in (float,int)}


def actual(pack,cid,mode,allow_area=False):
    unit=next(c for c in load_characters_from_packs(extra_packs=pack) if c["id"]==cid)
    p,q=Player(1,"P"),Player(2,"Q")
    game=Game([p,q])
    game.turn_number=1
    game.first_player=p
    def dummy(name):
        return dict(id=name,name=name,rank="NORMAL",skills=[],max_hp=100)
    game.deploy_rosters([[unit],[dummy("B"),dummy("D")]])
    source=p.characters[0]
    first,other=q.characters
    card=Card(p,unit["skills"][0],source)
    die=card.get_current_die(game)
    assert die.has_damage_part
    events=[]
    ctx=game.context
    original=ctx.dispatch_opcode
    def observe(op,timing):
        if timing=="BEFORE" and op in (OpCode.RESOLVE_HIT,OpCode.DAMAGE):
            events.append([op.name,getattr(ctx.event.get("target"),"id",None),bool(ctx.event.get("damage_part"))])
        return original(op,timing)
    with patch.object(ctx,"dispatch_opcode",observe):
        bridge.run_hit(game,card,die,first,mode)
    assert die.landed_hits==1 and sum(e[0]=="RESOLVE_HIT" for e in events)==1,events
    assert allow_area or other.hp==100
    return {"loss":100-first.hp,"other":100-other.hp,"events":events,"burn":first.statuses.get("Burn",0)}


def checks(where,serial):
    s,api=setup(where)
    results={}
    modes=("full","effects_only","damage_only")
    for scenario,expected in [("plain",[3,0,3]),("mixed",[5,2,3]),("marked",[5,0,5]),("stack",[5,2,3]),("stack_marked",[5,0,5]),("area",[2,0,2])]:
        pid=api("create_pack",name="Test"+scenario)["id"]
        cid=api("create",id=pid,name="Actor"+scenario,rank="NORMAL",max_hp=100,color="#abcdef")["id"]
        doc=api("workbench",pack=cid)["character"]
        assert all(sk["dice"][0]["entries"]==["1"] for sk in doc["skills"])
        mixed=deepcopy(serial["mixed"])
        extra=mixed["entries"][1]
        if scenario=="plain":
            mixed["entries"]=["3"]
        if scenario=="area":
            mixed["entries"]=["群体 2 穿甲"]
        if scenario.startswith("stack"):
            stack=deepcopy(serial["stack"])
            stack["operation"].update(code=["$event.target",2,"normal","slash","DAMAGE"],damage_part=scenario=="stack_marked")
            mixed["entries"]=["3",stack]
        if scenario=="marked":
            mixed["entries"]=["3",serial["legacy"]]
        if scenario=="mixed":
            extra["operation"]["plscript"]+=" | Apply Effect.Burn +1 -> @T"
            doc["skills"][1]["dice"][0]["entries"]=[serial["stack"],"2 穿甲",serial["tagged"],"1","群体 2 超穿甲"]
        doc["skills"][0]["dice"][0]=mixed
        def save(digest,draft):
            return api("save_character",pack=cid,digest=digest,draft=draft)
        if scenario=="mixed":
            partial=api("create",id=pid,name="Partial",rank="NORMAL",max_hp=100,color="#abcdef")["id"]
            def draft_only(bad,label=""):
                before=api("workbench",pack=partial)
                result=api("save_character",pack=partial,digest=before["revision"],draft=bad)
                assert result["warnings"]
                prior=api("workbench",pack=partial)["character"]
                assert prior["id"]==partial and prior["skills"][0]["dice"]==bad["skills"][0]["dice"]
                assert prior["skills"][0]["entries"]==bad["skills"][0]["entries"]
                if label:assert label in str(prior)
                rejected(lambda:api("publish",pack=partial,digest=result["revision"]),label)
                assert all(partial not in released.data for released in s.published())
            for k,v in (("authority",42),("protection",True),("when",[]),("hidden",True),("scope","global"),
                        ("target","self"),("studio_stack",True),("studio_contract","forged"),("trigger_type","event")):
                bad=deepcopy(doc)
                bad["skills"][0]["dice"][0]["entries"][1][k]=v
                draft_only(bad,k)
            for k in ("skills","dice","entries"):
                bad=deepcopy(doc)
                host=bad["skills"][0]
                if k!="skills":host=host["dice"][0]
                if k=="entries":host=host["entries"][1]
                host["unknown_meta"]={"x":1}
                draft_only(bad,"unknown_meta")
            for invalid in ("Operate Damage 5 -> @T","3 穿甲 | Operate Draw 1","群体 2 光点","-3"):
                bad=deepcopy(doc)
                bad["skills"][0]["dice"][0]["entries"][0]=invalid
                draft_only(bad)
            invalid=deepcopy(doc)
            invalid["skills"][0]["entries"]=["3"]
            draft_only(invalid)
            assert api("workbench",pack=cid)["revision"]==1
        assert save(1,doc)["revision"]==2
        reopened=api("workbench",pack=cid)["character"]
        assert reopened["skills"][0]["dice"][0]==mixed,(scenario,reopened["skills"][0]["dice"][0],mixed)
        if scenario=="mixed":
            face=reopened["skills"][1]["dice"][0]["entries"]
            assert face[1]=="2 穿甲" and face[2]["damage_part"]==serial["tagged"]["damage_part"]
            assert face[0]["operation"]==serial["stack"]["operation"] and face[3:]==["1","群体 2 超穿甲"]
        assert save(2,reopened)["revision"]==3
        damage,rules=_split_die_entries(mixed["entries"])
        assert [d["amount"] for d in damage]==[2 if scenario=="area" else 3]
        if scenario=="mixed":assert rules==["Bonus"]
        preview=[trial(api,cid,3,mixed,mode) for mode in modes]
        assert [-r.get("目标 · 生命",0) for r in preview]==expected,preview
        if scenario=="mixed":assert preview[1]["目标 · Burn"]==1
        assert api("publish",pack=cid,digest=3)["state"]=="direct"
        releases=s.published()
        played=[actual(releases,cid,mode,scenario=="area") for mode in modes]
        assert [r["loss"] for r in played]==expected, played
        if scenario=="mixed":assert played[1]["burn"]==1
        if scenario.startswith("stack"):
            assert played[0]["events"][-1]==["DAMAGE","B",scenario=="stack_marked"],played
        if scenario=="area":assert [r["other"] for r in played]==expected
        results[scenario]=dict(printed=damage,rules=rules,preview=preview,played=played)
    return results


def segments(where):
    s,api=setup(where)
    pid=api("create_pack",name="Segments")["id"]
    api("save_library",id=pid,version=0,runs={"Gift":"Run Bonus","Bonus":"Apply Effect.Energy +2 -> @S | Log"})
    private=api("book")["book"]
    assert "Gift" in private and "Gift" not in api("book",2)["book"]
    rejected(lambda:libraries.link({"plscript":"Run Gift"},api("book",2)["book"]))
    rejected(lambda:libraries.link({"plscript":"Run Gift","runs":{"Bonus":"Operate Draw 1"}},private))
    rejected(lambda:libraries.link({"plscript":"Run Demo.Gift","runs":{"Demo.Gift":"Operate Draw 1"}},private))
    api("submit_library",id=pid,version=1)
    api("promote",2,id=pid,version=1,namespace="Demo")
    public=api("book",2)["book"]
    assert "Gift" not in public and public["Demo.Gift"]["line"]=="Run Demo.Bonus"
    for key,book in (("Gift",private),("Demo.Gift",public)):
        branch=dict(plscript="Run "+key)
        lib={"choices":{"Menu":{"options":[dict(id="yes",label="OK",then=branch)]}}}
        result=content.trial(dict(edit=dict(line="Choose Menu | Publish Pulse",library=lib,trigger="on_turn_start",subject="owner"),
                                  host="passive",command="run",inputs={},pick="yes"),book)
        assert ("自身 · Energy",0,2) in result["rows"]
    for source in ("Get @S Effect.NoSuch999","Before Dice.NoSuchStage: | Operate Draw 1",
                   "Check False | True: | Set Val2 = 1 | Check-End | Val2 + 1",
                   "Set Val1 = 1 If False | Apply Effect.Burn +Val1 -> @T",
                   "Loop [0] -> Val1 | Set Val2 = 1 | Loop-End | Apply Effect.Burn +Val2 -> @T"):
        rejected(lambda:content.trial(dict(edit=dict(line=source,trigger="on_turn_start"),command="check",host="passive"),public))
    return {"private":True,"promoted":True,"menu":True,"publish":True}


if __name__=="__main__":
    subprocess.run(["node",str(HERE.parent/"tests/native-roundtrip.cjs"),str(STAGE)],check=True)
    report=contracts()
    report["trusted_memory"]=scoped_records()
    with tempfile.TemporaryDirectory(dir=STAGE) as tmp:
        report["hits"]=checks(Path(tmp),load(STAGE/"serializer.json"))
        (Path(tmp)/"segments").mkdir()
        report["libraries"]=segments(Path(tmp)/"segments")
    print(json.dumps(report,ensure_ascii=False))
    (STAGE/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    with zipfile.ZipFile(STAGE/"flow.zip") as archive:
        for name in ("test_workbench","test_native","test_drafts","test_sources","verify_contract"):
            path=STAGE/(name+".py")
            fixture=archive.read("verification/"+name+".py").decode()
            # Use only this build, never another installation.
            path.write_text("\n".join(line for line in fixture.splitlines() if not line.startswith("sys.path.insert")),encoding="utf8")
            subprocess.run([sys.executable,"-B",str(path)],cwd=STAGE,check=True,
                           env={**os.environ,"PYTHONPATH":str(APP),"PYTHONUTF8":"1"})
