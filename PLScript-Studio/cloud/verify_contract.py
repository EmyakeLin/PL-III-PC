from plscript_ide import content,contract_bridge as bridge
from loader import load_characters_from_packs
print(len(load_characters_from_packs()),len(bridge.language()["actions"]))
def attempt(line='Get @S-P Status.HandCount | Apply Effect.Energy +1 -> @S If Val >= 3',hand=3,custom=None):
 d={'edit':{'line':line,'subject':'owner','trigger':'on_turn_start','desc':'test','damage_part':False,'metadata':True,'library':{}},'command':'run','inputs':{'hand':hand},'host':'passive','custom_rules':custom or {}}
 return content.trial(d,{})["rows"]
assert attempt()==[("自身 · Energy",0,1)] and not attempt(hand=2)
assert attempt("Operate Shield normal, 3 -> @T | Operate Damage 5 -> @T | Log | Apply Effect.Energy + Val -> @S")[-1]==("自身 · Energy",0,2)
assert attempt("Apply Effect.Ember +1 -> @S",custom={"Ember":{"cap":4}})==[("自身 · Ember",0,1)]
assert set(bridge.actions()) | {"Ignite"} == set(bridge.language()["actions"])
from plscript_ide.contract_bridge import trial
def attempt(s,trigger="on_dice_hit",lib={},pick=None,book={},custom={}):
 data=dict(edit=dict(line=s,desc="test",target="/skills/1/dice/1",trigger=trigger,subject="owner",library=lib),command="trial",_trial_rules=custom,inputs={},pick=pick)
 r=trial(data,book)
 return r
lib=dict(choices=dict(Gift=dict(optional=True,title="Test",options=[dict(id="yes",label="OK",then=dict(plscript="Run Ember.Power"))])))
def menu(pick):
 return attempt("Choose Gift | Apply Effect.Burn +1 -> @T",lib=lib,pick=pick,book={"Ember.Power":{"line":"Apply Effect.Energy +2 -> @S"}})
assert len(menu(None)["choices"])==2 and not menu("")["rows"]
assert [r[-1] for r in menu("yes")["rows"]]==[2,1]
assert attempt("Adjust Cost -1","BEFORE PAY_COST")["rows"][0][-1]==5
attempt("Get @T-A Char.List:ID | Loop [List] -> Val1 | Get-Instance:ID Val1 -> Inst1 | Apply Effect.Burn +2 -> Inst1 | Loop-End")
attempt("Before Dice.Hit: | Adjust HitDamage +2","on_clash_win")
attempt("On Pulse: | Apply Effect.Burn +1 -> @T")
attempt("Publish Pulse")
attempt("Operate Damage 10%MaxHP, pierce -> @T Credit @D")
attempt("Apply Effect.Burn +9 -> @T | Operate Ignite -> @T")

from battle_mcp.hosting import Lobby
l=Lobby(13,mount="/pls")
lineup=l.lineup("regular","online")
print(len(lineup["catalog"]),[r["id"] for r in lineup["catalog"] if r["id"].endswith("_plscript")])
from pathlib import Path
active = {c["id"] for c in load_characters_from_packs() if c["id"].endswith("_plscript")}
assert {r["id"] for r in lineup["catalog"] if r["id"].endswith("_plscript")} == active
assert all(i in {r["id"] for r in lineup["catalog"]} for i in ("waa_lake","plan_b_sa"))
l.create(dict(mode="regular",variant="hotseat",roster=[["plan_b_sa"],["waa_lake"]]))
for r in lineup['catalog']:
 if r['id'].endswith('_plscript'):
  print(r['id'],end=' ')
  l.create(dict(mode='regular',variant='hotseat',roster=[[r['id']],['waa_lake']]))
print(l.room_count)
l.close()
