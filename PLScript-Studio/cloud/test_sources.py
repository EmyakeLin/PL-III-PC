"""Isolated Studio contract checks, including the actor behind a counter."""
from unittest.mock import patch

from context.context import Context
from models.opcode import OpCode
from plscript_ide import content, contract_bridge


def run(line, subject="target", *, trigger="AFTER RESOLVE_HIT", library=None, pick=None, **inputs):
    return content.trial(dict(edit=dict(line=line,subject=subject,trigger=trigger,desc="Source",
                                        library=library or {},metadata=True,damage_part=False),
                              host="passive",command="run",inputs=inputs,pick=pick,custom_rules={}),{})


def changes(report):
    return {k:b-a for k,a,b in report["rows"]}


def check():
    discovery=contract_bridge.language()["discovery"]
    assert discovery["roots"]["@F"]=="Character" and discovery["roots"]["@F-P"]=="Player"
    assert "Char.List" in discovery["groups"]["@F-A"]
    line="Apply Effect.Burn +2 -> @F"
    observed=[]
    original=Context.dispatch_opcode
    def watch(ctx,op,timing):
        if timing=="BEFORE" and op in (OpCode.STATUS,OpCode.RESOLVE_HIT):
            observed.append((op,ctx.event["source"],ctx.event["target"]))
        return original(ctx,op,timing)
    with patch.object(Context,"dispatch_opcode",watch):
        assert changes(run(line))=={"对方 · Burn":2}
    (_,a,b),(_,issuer,target)=observed
    assert issuer is b and target is a and a is not b
    assert a.statuses["Burn"]==2 and not b.statuses.get("Burn")
    assert changes(run(line,"source"))=={"自身 · Burn":2}
    assert changes(run(line,origin="same"))=={"自身 · Burn":2}
    assert changes(run(line,origin="ally"))=={"友方 · Burn":2}
    assert changes(run(line+" | Apply Effect.Burn +3 -> @S | Apply Effect.Burn +4 -> @T","any"))=={
        "自身 · Burn":3,"友方 · Burn":2,"目标 · Burn":4}
    assert changes(run("Get @F-P Status.HandCount | Apply Effect.Burn +Val -> @F",sourceHand=5))=={"对方 · Burn":5}
    assert changes(run(line+"-A"))=={"对方 · Burn":2,"对方队友 · Burn":2}
    for event in ("on_battle_start","on_turn_prepared"):
        assert not changes(run(line+" If @F != None | "+line+"-A","owner",trigger=event))
    assert changes(run("Choose Menu | Run Counter",pick="a",library={
        "runs":{"Counter":line},"choices":{"Menu":{"title":"Pick","options":[
            {"id":"a","label":"A","then":{"plscript":"Apply Effect.Burn +1 -> @F"}}]}}}))=={"对方 · Burn":3}
    hit=dict(type="slash",level=3,entries=["3",dict(trigger="on_dice_hit",subject="source",
                    description="Burn",operation=dict(plscript=line))])
    report=content.trial(dict(command="run",host="dice",edit={"hit":hit},inputs={},custom_rules={}),{})
    assert changes(report)["自身 · Burn"]==2 and changes(report)["目标 · 生命"]==-3
    print("Event source: real hit + issuing character, subject, group, hand, absence, Choose/Run, whole die OK")


if __name__=="__main__":
    check()
