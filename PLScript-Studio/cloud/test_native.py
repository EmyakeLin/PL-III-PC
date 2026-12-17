"""Mixed release, VM, guard and isolated preview regression."""
from copy import deepcopy
from pathlib import Path
import sys, json, tempfile, time
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/".plscript-release/cloud-workbench"))
from plscript_ide.studio import Studio,sha
from plscript_ide.content import trial
from entry.studio_stack import Native,prepare
from entry.entry import Entry
from entry.effects import run_effect
from loader import load_characters_from_packs
from player.player import Player
from game import Game

def native(code,trigger="on_turn_start"):
    return dict(trigger=trigger,subject="owner",description="Native",operation=dict(op="program",code=code),studio_other="NOT_ON_ROSTER")
def pipes(line):
    return dict(trigger="on_turn_start",subject="owner",description="Pipe",operation=dict(plscript=line),studio_other="NOT_ON_ROSTER")
def invalid(f):
    try:f()
    except ValueError:return
    raise AssertionError("Bad operation accepted")
def check(root):
    s=Studio(root/"example.db")
    with s.connect(True) as db:
        for uid in (1,2):
            db.execute("INSERT INTO accounts VALUES(?,?,?,?,?)",(uid,"Author"+str(uid),b"",b"",2 if uid==1 else 1))
            db.execute("INSERT INTO sessions VALUES(?,?,?)",(sha(str(uid)),uid,int(time.time())+3600))
    def api(cmd,uid=1,**kw):return s.api(str(uid),dict(command=cmd,**kw))
    pid=api("create_pack",name="Mixed")["id"]
    cid=api("create",id=pid,rank="NORMAL",max_hp=18,color="#889966",name="Tester")["id"]
    base=api("workbench",pack=cid)
    draft=base["character"]
    common=base["shared"]["data"]
    common["status_rules"]["Ember"]=dict(description="Shield",cap=5)
    common["status_entries"]["Ember"]=[native(["$self","normal","$self","Ember","STATUS_COUNT","SHIELD"])]
    common["faction_passives"][0]["entries"]=[native(["$self","Ember",2,"STATUS"],"on_battle_start")]
    draft["passive_skills"][0]["entries"]=[pipes("Apply Effect.Ember +1 -> @S"),native(["$self","normal",1,"SHIELD"])]
    draft["skills"][0]["entries"]=[pipes("Operate Heal 1 -> @S"),native(["$event.target","Ember",2,"STATUS"],"on_skill_use")]
    draft["skills"][0]["dice"][0]["entries"].append(native(["SHIELD normal 1 $self"],"on_dice_hit"))
    def update(item):return api("save_character",pack=cid,digest=1,draft=item,shared=common,shared_revision=0)
    partial=api("create",id=pid,rank="NORMAL",max_hp=18,color="#889966",name="Partial")["id"]
    revision=1
    for bad in [[],["ADD"],[1],["$self.data","POP"],["$event","POP"],[{"literal":[]}, "POP"],
                ["$self","Ember",1,{"call":"STATUS","with":{"authority":1}}],["EVAL"],[True,[1],"WHEN"],
                [1,"SCHEDULE_EFFECT"],["$event.target","private",1,"SET_CHARACTER_STATE","POP"]]:
        doc=api("workbench",pack=partial)["character"]
        doc["passive_skills"][0]["entries"]=[native(bad)]
        result=api("save_character",pack=partial,digest=revision,draft=doc)
        revision=result["revision"]
        assert result["warnings"] and api("workbench",pack=partial)["character"]==doc
        invalid(lambda:api("publish",pack=partial,digest=revision))
        assert not s.published()
        assert api("workbench",pack=cid)["shared"]["revision"]==0
    assert update(draft)["revision"]==2
    assert api("publish",pack=cid,digest=2,shared_revision=1)["state"]=="direct"
    snapshot=s.published()
    assert "NOT_ON_ROSTER" not in snapshot[0].data
    pool=load_characters_from_packs(extra_packs=snapshot)
    unit=next(c for c in pool if c["id"]==cid)
    foe=dict(next(c for c in pool if not c.get("community")),id="foe",skills=[],passive_skills=[],faction_passives=[])
    p,q=Player(1,"P"),Player(2,"Q")
    game=Game([p,q])
    game.deploy_rosters([[unit],[foe]])
    x,y=p.characters[0],q.characters[0]
    ctx=game.context
    damage=native(["$event.target",1,"normal","slash","DAMAGE"],"on_dice_hit")
    damage["operation"]["damage_part"]=True
    printed=Entry.from_spec(x,dict(damage,studio_stack=True))
    assert printed.operation["damage_part"] and printed.compiled_operation.damage
    key="Ember〔"+pid+"〕"
    assert x.statuses[key]==2
    def execute(code):
        e=Entry.from_spec(x,dict(native(code),studio_stack=True))
        assert isinstance(e.compiled_operation,Native)
        with ctx.binding(source=x,target=y):
            run_effect(ctx,e,e.compiled_operation)
    execute(["$event.target","Ember",2,"STATUS"])
    assert y.statuses[key]==2
    ctx.dispatch_pipeline("on_turn_start",source=None,target=None,side=None)
    assert x.statuses[key]==3 and x.shield in (3,4) and y.shield==2,(x.shield,y.shield)
    ctx.stack=[99]
    execute(["$event.target","z",True,"SET_CHARACTER_STATE"])
    assert not y.rule_state.get("studio.z") and ctx.stack==[99]
    execute([1,0,"FLOOR_DIV","POP"])
    assert ctx.stack==[99]
    ctx.stack=[]
    execute([{"schedule":{"source":"$self","target":"$event.target","event":"on_turn_prepared","uses":1,
        "after_turns":1,"through_turns":1,"require_source_alive":True,"require_target_alive":True,
        "capture":{"bonus":2},"then":["$event.target","normal","$event.scheduled.capture.bonus","SHIELD"]}}])
    assert ctx.scheduled_effects
    game.turn_number+=1
    ctx.dispatch_pipeline("on_turn_prepared",source=None,target=None,side=None)
    assert y.shield==4 and not ctx.scheduled_effects
    def simulate(code,hand=3):
        return api("run",pack=cid,digest=2,host="passive",edit=dict(program=code,subject="source",trigger="on_turn_start"),inputs={"hand":hand})
    sample=["$player","hand","ZONE_CARDS","SIZE",3,"GE",["$self","energy",1,"STATUS"],"WHEN"]
    assert not simulate(sample,2)["rows"]
    result=simulate(sample)
    assert result["trace"][-1]["depth"]==0 and result["rows"][0][2]==1
    assert simulate(["$self","key",True,"SET_TURN_STATE","$self.turn_state","key",False,"LOOKUP",["SHIELD normal 1 $self"],"WHEN"])["rows"]
    invalid(lambda:simulate([1,0,"FLOOR_DIV","POP"]))
    invalid(lambda:simulate([256,[True],[],"REPEAT_WHILE"]))
    draft["passive_skills"][0]["entries"][1]=native(["SHIELD normal 4 $self"])
    api("save_character",pack=cid,digest=2,draft=draft,shared_revision=1)
    assert api("publish",pack=cid,digest=3,shared_revision=1)["state"]=="pending"
    assert s.published()==snapshot
    change=api("me")["packs"][0]["change"]["id"]
    diff=api("change_detail",2,id=change)["diff"]
    assert "NOT_ON_ROSTER" not in diff and "SHIELD normal 4" in diff
    api("review_change",2,id=change,approve=True)
    assert "SHIELD normal 4" in s.published()[0].data
    print("Mixed native/PLScript, all hosts, isolation, deferred block, VM trial, live review and hidden drafts OK")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:check(Path(tmp))
