"""Studio authoring and battle registration share the live native contracts."""
import re
from functools import lru_cache
from types import SimpleNamespace

from entry.pls.binding import ROOTS, GROUP_ROOTS, SELECT_SOURCE, TARGET_SELECTION, separate
from entry.pls.native import Native
from models.observations import members, models, memory_action, slot, compatible
from models.actions import actions  # public inspection API
from loader import PACKS, _read_pack, _shared_effects


@lru_cache(maxsize=1)
def definitions():
    result = _shared_effects(PACKS)
    for path in sorted(PACKS.glob("*.json")):
        _read_pack(path, result)
    return result


def scoped(pid, name):
    return "Pack" + pid + "_" + name


def references(line):
    for raw in separate(line, r"(?<!\|)\|(?!\|)"):
        text = separate(raw.strip(), r" If ")[0]
        if text.startswith("Run "):
            yield text[4:].strip()


def scoped_conditions(spec, pid):
    """Rebase existing trusted record references when an entry gets a pack ID.

    The workbench checks ownership against the stored revision first. Keep
    source conditions unchanged and leave literal programs and operands opaque.
    """
    if not pid or "when" not in spec:
        return spec
    from models.observations import memory_key
    def visit(value):
        if isinstance(value,list):
            return [visit(item) for item in value]
        if not isinstance(value,dict) or "literal" in value:
            return value
        result = {key:visit(item) for key,item in value.items()}
        field, key = value.get("field"),value.get("key")
        if (isinstance(field,str) and field.endswith((".turn_state",".rule_state",".use_state"))
                and isinstance(key,str) and key.startswith("plscript/")):
            name = key.rsplit("/",1)[-1]
            new = memory_key(name,pid)
            if key not in (memory_key(name,None),new):
                raise ValueError("原生条件不能引用其他卡包的记录。")
            result["key"] = new
        return result
    return {**spec,"when":visit(spec["when"])}


def bind(spec, custom=(), pid="trial", owner="dynamic", *, check_only=False):
    spec=scoped_conditions(spec,pid)
    op=spec["operation"]
    if op.get("op")=="program":
        return spec
    from copy import deepcopy
    op = deepcopy(op)
    branches = [op, *(item["then"] for choice in op.get("choices",{}).values()
                      for item in choice["options"])]
    # Qualification is a pack boundary. Authority comes only from the
    # registered definitions, including for check-only and unused Run bodies.
    rules = definitions().status_rules.copy()
    def qualify(line):
        def resolve(match):
            key = match[1]
            if not key or key in definitions().status_rules:
                return match[0]
            if key not in custom:
                raise ValueError("当前卡包没有登记 Effect."+key)
            name = scoped(pid,key)
            rules[name] = dict(custom[key],studio_pack=pid)
            return "Effect."+name
        return re.sub(r'"(?:[^"\\]|\\.)*"|(?<![\w.])Effect\.(\w+)',resolve,line)
    for branch in branches:
        branch["plscript"]=qualify(branch["plscript"])
        branch["runs"]={k:qualify(v) for k,v in branch.get("runs",{}).items()}
    return Native(SimpleNamespace(status_rules=rules),pack=pid,community=True).entry(dict(spec,operation=op),owner=owner)


def authoring(scope):
    """Export the native declarations once. Binding and execution stay server-side."""
    from game import Game  # register the game and pipeline observation models
    from pipeline.timings import wait_headers
    roots={token:kind for token,(_,kind) in ROOTS.items()}
    fields={}
    storage=[]
    for cls in models():
        name=cls.__name__
        fields[name]={key:dict(result=m.result,args=m.args,own=m.private and not m.count)
                      for key,m in members(cls).items()}
        if memory_action(name):
            storage.append(name)
    groups={token:scope.complete("Get "+token+" Char.") for token in GROUP_ROOTS}
    actions_by_name={}
    for name in scope.complete("Operate "):
        spec,inputs=scope.signature(name)
        params=[dict(name=k,kind=p.kind,domain=p.domain,values=p.accepted_values())
                for k,p in inputs]
        receivers=[model for model in fields
                   if spec.owner and any(compatible(kind,model) for kind in spec.owner.split("|"))]
        actions_by_name[name]=dict(owner=spec.owner,receivers=receivers,inputs=params,result=spec.result)
    kinds={m["result"] for table in fields.values() for m in table.values()}
    kinds.update(a["result"] for a in actions_by_name.values() if a["result"])
    return dict(roots=roots,groups=groups,actions=actions_by_name,fields=fields,storage=storage,
                slots={kind:slot(kind) for kind in kinds},headers=wait_headers(community=True),
                selectors={SELECT_SOURCE:scope.complete("Get "+SELECT_SOURCE+" "+TARGET_SELECTION)})


def language():
    from entry.studio_stack import vocabulary
    from . import workspace as ws
    scope=Native(definitions(),community=True).scope
    discovery=authoring(scope)
    rules={key:rule for key,rule in definitions().status_rules.items() if scope.effects.visible(key)}
    words=set(discovery["actions"])|set(ROOTS)|set(GROUP_ROOTS)
    words.update("Get Apply Operate Set Spend Spend:Full Transfer Check True: False: Check-End Loop Loop-End If Run Log Find Val Inst List Bool None Round Round-Down Round-Up Abs Max Min Choose Publish On Before After Break Continue Cancel Adjust Credit Add-Item Remove-Item Add-Item:0 Get-Instance:ID All in %MaxHP".split())
    words.add(TARGET_SELECTION)
    words.update(word for values in discovery["groups"].values() for word in values)
    words.update("Status."+key for table in discovery["fields"].values() for key in table)
    words.update(scope.effects.complete(""))
    words.update(k+":" for k in discovery["headers"])
    return dict(stackWords=vocabulary(),trialEffects=list(rules),triggers=ws.TRIGGERS,subjects=ws.SUBJECTS,
                actions=list(discovery["actions"]),words=sorted(words),discovery=discovery,
                effects={k:r.get("display_name",k) for k,r in rules.items()})


def trial(data,book):
    from .workspace import new_entry
    from .community import validate_entry
    from .preview import preview, TRIAL_FIELDS
    from .libraries import link
    e=data['edit']
    spec=new_entry(dict(e,desc=e.get("desc") or "试算"))
    spec['operation']=link(spec['operation'],book)
    custom=data['_trial_rules']
    host=e['target']
    owner='Dice' if '/dice/' in host else 'Card' if '/skills/' in host else 'Character'
    validate_entry(spec,custom=custom,owner=owner)
    if data["command"]=="check":
        return {"steps":separate(e["line"],r"(?<!\|)\|(?!\|)")}
    def attempt(values):
        return preview(spec,host,values,community=True,custom=custom,pick=data.get("pick"),
                       fixture=data.get("_trial_fixture"))
    if data["command"]=="sweep":
        axis,points=data['axis'],data['points']
        if (axis not in TRIAL_FIELDS|{"hand","budget","personal","sourceHand"}|{k+s for k in ("self","target") for s in custom}
            or not isinstance(points,list) or not 0<len(points)<=21 or not all(type(v) is int and 0<=v<=999 for v in points)):
            raise ValueError("试算需要已知输入和 1 至 21 个整数。")
        return {"series":[{"rows":attempt({**data['inputs'],axis:v})["rows"]} for v in points]}
    return attempt(data.get("inputs",{}))


def host_type(path):
    if "status_entries" in path:
        return "Character"
    return "Dice" if "dice" in path else "Card" if "skills" in path else "Character"


def trial_hit(data,book):
    from .community import validate
    from .workbench import die
    from .preview import preview
    if data["host"]!="dice" or data["command"] not in ("run","check"):
        raise ValueError("请在骰面上进行命中试算。")
    raw=die(data["edit"]["hit"])
    custom=data["_trial_rules"]
    doc=validate({"skills":[{"dice":[raw],"entries":[]}]},book=book,custom=custom)
    hit=doc["skills"][0]["dice"][0]
    for i,spec in enumerate(hit["entries"]):
        if type(spec) is str:
            continue
        if spec["operation"].get("op")=="program":
            spec["studio_stack"]=True
        else:
            hit["entries"][i]=bind(spec,custom,owner="Dice")
    if data["command"]=="check":
        return {"steps":len(hit["entries"])}
    mode=data["edit"].get("mode","full")
    if mode not in ("full","effects_only","damage_only"):
        raise ValueError("未知的命中模式。")
    return preview({},data["edit"]["target"],data.get("inputs",{}),community=True,
                   pick=data.get("pick"),custom=custom,hit=hit,hit_mode=mode,fixture=data.get("_trial_fixture"))


def trial_payment(ctx,card,fields,budget,personal):
    """Construct the payment event at the actual opcode, including zero-cost success."""
    from models.opcode import OpCode
    player=card.player
    ctx.eval_block([player,budget,personal,OpCode.RESET_COST])
    if fields["timing"]=="BEFORE":
        ctx.stack[-2]=card
        fields.update(player=player,paid=False,common_spent=0,personal_spent=0,resource_paid=None,
                      failure_reason=None,use_discount=0)
        return
    with ctx.binding(source=card.character,side=player.side,card=card,target=fields.get("target")):
        ctx.stack.extend((card,card.cost))
        event=ctx.execute_op(OpCode.PAY_COST,result_field=None,use_discount=0)
    if not event:
        raise ValueError("支付已取消，不会进入 AFTER PAY_COST。")
    fields.update(event)


def run_hit(game, card, die, target, mode):
    """Run the native hit packet, including on-hit broadcasts and mode filtering."""
    from models.duel import DuelSlot
    duel=DuelSlot(game)
    game.duelspace.append_new_duel(duel)
    duel.add_content(1,card)
    pipeline=game.pipeline
    pipeline.start_duel_combat()
    side=pipeline.side_pipelines[1]
    side.card,side.die,side.target=card,die,target
    die.attack_redirected=True
    die.attack_target=target
    die.queued_hits.append((mode,None))
    for _ in pipeline._hit(side,automatic=False):
        pass


def budget(vm,pack):
    from entry.plscript.limits import Turn
    if getattr(vm,"contract_turn",None)!=vm.game.turn_number:
        vm.contract_turn=vm.game.turn_number
        vm.contract_counts={}
    return vm.contract_counts.setdefault(pack,Turn(vm.game.turn_number))


def charge(vm,op,scope):
    counts=budget(vm,op.pack)
    counts.charge("steps",65536)
    if len(vm.executions)>20:
        raise ValueError("本次结算的连锁触发过深。")
    if op.interface=="execute":
        counts.charge("actions",4096, op.batch_size)
    if op.delay and len(vm.scheduled_effects)>=512:
        raise ValueError("已达到预约上限。")
    trace=getattr(vm,"studio_trace",None)
    if trace is not None and len(trace)<80:
        vals={k:v for k,v in scope.items() if type(v) in (int,float,bool,str) and not k.startswith("_")}
        trace.append(dict(command=op.key or op.interface,pipeIndex=op.pipe,ran=True,values=vals))


def constrain(action,values,view,vm,receiver):
    from entry.plscript.limits import before
    from entry.entry import character_of
    if any(type(v) in (int,float) and abs(v)>1000000 for v in values):
        raise ValueError("操作数值超出安全范围。")
    counts=budget(vm,view.pack)
    for (key,p),v in zip(action.inputs,values):
        if key in ("count","offset","position") and type(v) is int and abs(v)>128:
            raise ValueError("单次创建、定位数量不能超过 128。")
        if isinstance(v,(list,tuple)) and len(v)>256:
            raise ValueError("列表超过 256 项。")
        if p.domain=="memory" and action.signature.memory and not view.visible(receiver):
            raise ValueError("无法写入隐藏对象。")
    if action.opcode and vm.executions:
        actor=character_of(vm.executions[-1].entry.owner)
        frame=SimpleNamespace(ctx=vm,actor=actor,mutations=0)
        before(frame,action.native_name,(receiver,*values))
    counts.charge("calls",8192)


def checked_step(vm,pack):
    budget(vm,pack).charge("tokens",120000)
    if len(vm.stack)>1024:
        raise ValueError("操作栈空间不足。")
    if vm.stack:
        val=vm.stack[-1]
        if type(val) in (int,float) and not -10**12<=val<=10**12:
            raise ValueError("数值超出运行范围。")
        if isinstance(val,(tuple,list)):
            pending=[val]
            available=512
            while pending:
                group=pending.pop()
                available-=len(group)
                if available<0:
                    raise ValueError("列表超出运行范围。")
                pending.extend(v for v in group if isinstance(v,(tuple,list)))


def control(vm,pack,node):
    counts=budget(vm,pack)
    counts.charge("steps",65536)
    if "menu" in node or "select" in node:
        counts.charge("choices",48)
    if "wait" in node and len(vm.scheduled_effects)>=512:
        raise ValueError("已达到预约上限。")


def deliver(vm,pack,fn):
    try:
        return fn()
    except (ValueError, ArithmeticError, LookupError, TypeError, AttributeError, RecursionError) as exc:
        if getattr(vm,"_player_trial",False):
            raise
        import logging
        counts=budget(vm,pack).counts
        if counts["errors"]<4:
            logging.getLogger(__name__).warning("Skipped invalid studio delivery: %.160s",exc)
        counts["errors"]+=1
