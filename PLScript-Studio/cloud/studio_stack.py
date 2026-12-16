"""Player-authored programs run through the native compiler, binder and Context VM."""
import json, re
from dataclasses import dataclass
from .compiler import Program, Local, Field, Access, Invocation, Word, compile_program
from .commands import expand_command
from .entry import character_of,kind_of
from .scheduling import ScheduledProgram, ScheduleTerms, CaptureValues
from models.opcode import OpCode
from models.opcodes import OPERANDS
from models.character import SHIELD_FIELDS
from .plscript import limits
from .plscript.runtime import Frame

MATH=set("ADD SUB MUL DIVIDE FLOOR_DIV MIN MAX CLAMP GE LE LT GT SAMPLE_INT".split())
PURE=MATH | set("POP DUP SWAP EQ IS AND OR NOT COALESCE SIZE FIRST LOOKUP ZONE_CARDS WHEN IF_ELSE EACH FILTER MAP ROUND_TRIGGER_COUNT".split())
WORDS=dict(STATUS_ACTIVE=2,STATUS_COUNT=2,SHIELD_COUNT=2,STORE=2,CHARACTER_OF=1,CARD_COST=1,CONTAINS=2,REPEAT_WHILE=3)
MUTATE=set("""SHIELD STATUS SPEND_STATUS HEAL DRAW DAMAGE REAL_DAMAGE LIGHTCORE_DAMAGE LOSE_HP
STAGGER DIE_BASE_ADD DIE_FINAL_ADD DIE_LEVEL_ADD SKILL_FINAL_ADD SKILL_LEVEL_ADD NEXT_TURN_COST
SET_CHARACTER_STATE SET_TURN_STATE SET_DIE_STATE SET_SKILL_STATE RECORD_ROUND_TRIGGER
REPEAT_DIE REROLL_DIE NEGATE_SKILL""".split())
ALLOWED=PURE | MUTATE | set(WORDS)
RESULTS=set("actual_delta result paid_in_full amount previous_stacks current_stacks spent restored lost".split())
EVENT=set("source target item card die opponent_die opponent_card holder side maximum amount actual_delta lost previous_stacks current_stacks damage_amount damage_die damage_source".split())
PATHS=set("""hp max_hp lightcore_hp max_lightcore_hp is_alive speed shield id name type level modified_level base_value
final_bonus cost character player card characters side turn_number turn_state use_state rule_state destroyed""".split())
STATE={"turn_state","rule_state","use_state"}
ADJUST={"BEFORE RESOLVE_FINAL_SCORE","BEFORE PAY_COST","BEFORE RESTORE_STATUS_STACKS","BEFORE RESOLVE_STATUS_AMOUNT"}
def vocabulary():
    special={"STATUS_ACTIVE":"target status","STATUS_COUNT":"target status","SHIELD_COUNT":"target shield_kind",
             "STORE":"value key","CHARACTER_OF":"owner","CARD_COST":"card","CONTAINS":"collection item",
             "REPEAT_WHILE":"limit condition_block body"}
    return {k:special[k].split() if k in special else OPERANDS[OpCode[k]] for k in sorted(ALLOWED)}
NAME=re.compile(r"[^\W\d]\w{0,47}\Z")

def require(condition,message):
    if not condition: raise ValueError(message)

def scalar(x):
    if x is None or type(x) is bool:return True
    if type(x) in (float,int):return -1000000<=x<=1000000
    return type(x) is str and len(x)<=160 and not any(c in x for c in "\r\n\0")

def safe_expand(text):
    parts=text.split()
    if not parts or (len(parts)==1 and parts[0]!="CEIL_DIV"):return None
    require(parts[0] in ALLOWED|{"CEIL_DIV"},"不支持这条简写，请用原生指令数组。")
    return expand_command(text)

def structure(items,depth=0):
    require(isinstance(items,list) and depth<=12,"指令必须是数组，嵌套最多 12 层。")
    for x in items:
        if isinstance(x,list):structure(x,depth+1)
        elif isinstance(x,dict):
            if set(x)=={"schedule"}:
                from plscript_ide.workspace import TRIGGERS
                s=x["schedule"]
                require(isinstance(s,dict) and s.get("event") in TRIGGERS and " " not in s["event"] and
                        "when" not in s and s.get("event_type","pipeline")=="pipeline" and s.get("source")=="$self"
                        and s.get("target") in ("$self","$event.target") and type(s.get("uses")) is int and
                        1<=s["uses"]<=16 and type(s.get("through_turns")) is int and s["through_turns"]<=8192,
                        "预约需要已开放的管道、明确的对象、结束回合和 1 至 16 次使用次数。")
                cap=s.get("capture",{})
                require(isinstance(cap,dict) and len(cap)<=12 and all(NAME.fullmatch(k) and scalar(v) for k,v in cap.items()),"预约只能捕获简单值。")
                structure(s.get("then"),depth+1)
            elif "call" in x:
                require(set(x)<={"call","result","default"} and x["call"] in MUTATE and x.get("result") in RESULTS|{None}
                    and scalar(x.get("default")),"只可调用已开放的操作并读取指定回执。")
            elif "field" in x:
                require(set(x)<={"field","default"} and isinstance(x["field"],str) and scalar(x.get("default")),"无效字段。")
            elif "local" in x:
                require(set(x)=={"local"} and isinstance(x["local"],str) and NAME.fullmatch(x["local"]),"无效局部变量。")
            else:require(set(x)=={"literal"} and scalar(x["literal"]),"只允许简单常量、局部变量、字段、操作回执或有限预约。")
        else:require(scalar(x),"请检查常量的长度、数值和类型。")

def path_allowed(parts):
    return len(parts)<=4 and all(k in PATHS and (k not in STATE or i==len(parts)-1) for i,k in enumerate(parts))

def valid_field(field):
    root,*rest=field.split(".")
    if root=="event":
        if len(rest)==3 and rest[:2]==["scheduled","capture"]:return NAME.fullmatch(rest[-1])
        if not rest or rest.pop(0) not in EVENT:return False
    elif root=="game":return rest==["turn_number"]
    elif root=="player" and rest==["cardspace","hand","content"]:return True
    return path_allowed(rest)

def op_name(node):
    if isinstance(node,Invocation):return node.opcode.name
    if isinstance(node,(Word,OpCode)):return node.name
    return None

def verify(program,initial=0):
    # Stack slots are values (None) or syntactically quoted blocks (integer net output).
    slots=[None]*initial
    for i,node in enumerate(program.instructions,1):
        name=op_name(node)
        if isinstance(node,Program):
            slots.append(verify(node))
            continue
        if isinstance(node,ScheduledProgram):
            require(verify(node.program)==0,"预约执行结束时需要空栈。")
        if isinstance(node,Field):require(valid_field(node.name),"线上不开放 $"+node.name)
        if isinstance(node,Access):require(path_allowed(node.path),"线上不开放这个字段。")
        if name:
            require(name in ALLOWED or name=="SCHEDULE_EFFECT",f"第 {i} 步 {name} 尚未开放。")
            count=WORDS[name] if name in WORDS else len(OPERANDS[OpCode[name]])
            output=int(name in PURE or name in WORDS)
            if name=="DUP" or name=="SWAP":output=2
            elif name in ("POP","STORE","WHEN","EACH","REPEAT_WHILE"):output=0
            if isinstance(node,Invocation):output=int(node.result is not None)
        elif isinstance(node,CaptureValues):count,output=len(node.names),1
        else:
            require(isinstance(node,(Field,Local,Access,ScheduledProgram,ScheduleTerms)) or scalar(node),"这类指令不能在线上执行。")
            count,output=int(isinstance(node,Access)),1
        require(len(slots)>=count,f"第 {i} 步 {name or '取值'} 需要 {count} 项，栈中只有 {len(slots)} 项。")
        args=slots[len(slots)-count:]
        del slots[len(slots)-count:]
        if name=="IF_ELSE":
            require(args[1] is not None and args[1]==args[2] and args[0] is None,"IF_ELSE 两个指令块需要留下相同数量的值。")
            output=args[1]
        elif name in ("WHEN","EACH","FILTER","MAP","REPEAT_WHILE"):
            blocks={"WHEN":[0],"EACH":[0],"FILTER":[1],"MAP":[1],"REPEAT_WHILE":[1,0]}[name]
            require(args==[None]+blocks,f"{name} 需要指令块，执行后依次留下 {blocks} 项。")
        else:require(all(x is None for x in args),"指令块只能交给控制指令。")
        slots.extend([None]*output)
        require(len(slots)<=128,"栈超过 128 项。")
    require(all(x is None for x in slots),"指令块尚未执行。")
    return len(slots)

@dataclass(frozen=True)
class Native:
    program: Program
    damage: bool
    adjust: bool

def prepare(op,trigger=""):
    require(type(op) is dict and op.get("op")=="program" and set(op)<={"op","code","damage_part"}
            and type(op.get("damage_part",False)) is bool,"原生栈操作需要 op、code 和可选的 damage_part。")
    code=op.get("code")
    require(type(code) is list and code and len(json.dumps(code,ensure_ascii=False))<=16384,"请提供非空指令数组，最多 16384 字符。")
    try:
        structure(code)
        compiled=compile_program(code,expand=safe_expand)
        adjust=False
        try:balance=verify(compiled)
        except ValueError:
            if trigger not in ADJUST:raise
            balance=verify(compiled,1)-1
            adjust=True
        require(not balance,f"程序结束时栈上还剩 {balance} 项，请消费结果或用 POP。")
        return Native(compiled,op.get("damage_part",False),adjust)
    except (KeyError,TypeError,AttributeError,IndexError,RecursionError,OverflowError) as exc:
        raise ValueError("无法解析原生指令，请检查名称和参数。") from exc

def state_key(frame,k):
    require(type(k) is str and NAME.fullmatch(k),"状态键需要简单名称。")
    return frame.state_key("State."+k)

def status_name(frame,k):
    require(type(k) is str and 0<len(k)<=40,"请提供状态名称。")
    from models.observations import effect_rule
    from plscript_ide.contract_bridge import scoped as key
    rules=frame.actor.status_rules
    if effect_rule(rules,k,None) is not None:
        return k
    scoped=key(frame.pack_id,k)
    require(effect_rule(rules,scoped,frame.pack_id) is not None,"卡包没有定义状态 "+k)
    return scoped

def scalar_result(v):
    return type(v) in (int,float) and abs(v)<=1000000

def describe(v):
    if isinstance(v,list):return "列表 × "+str(len(v))
    if isinstance(v,dict):return "状态表"
    if isinstance(v,(ScheduleTerms,ScheduledProgram)):return "预约"
    if scalar(v):return v
    return str(getattr(v,"name",type(v).__name__))[:60]

class Guard:
    community=True
    state_key=Frame.state_key
    effect=Frame.effect
    report=Frame.report
    def __init__(self,ctx,entry,native,trace=None):
        self.ctx,self.entry,self.native,self.trace=ctx,entry,native,trace
        self.actor=character_of(entry.owner)
        owner=self.actor.data.get("community_pack")
        self.pack_id=self.actor.status_rules.get(entry.status_name,{}).get("studio_pack") or owner or "trial"
        self.foreign=bool(self.pack_id!=owner)
        self.mutations=0
        self.steps=0
    def args(self,name,vm):
        n=WORDS[name] if name in WORDS else len(OPERANDS[OpCode[name]])
        require(len(vm.stack)>=n,"指令参数不足。")
        a=vm.stack[-n:] if n else []
        if name in MATH:require(all(map(scalar_result,a)),"算术运算需要有效数字。")
        if name in {"DIVIDE","FLOOR_DIV"}:require(a[-1]!=0,"除数不能为零。")
        if name in ("EQ","IS","CONTAINS"):
            require(not any(isinstance(v,(dict,list,tuple)) for v in (a[1:] if name=="CONTAINS" else a)),"请比较单个值。")
        if name=="REPEAT_WHILE":require(type(a[0]) is int and 0<=a[0]<=128,"每次最多循环 128 次。")
        if name in ("EACH","FILTER","MAP","CONTAINS","FIRST","SIZE"):
            require(isinstance(a[0],(tuple,list)) and len(a[0])<=256,"请使用至多 256 项的列表。")
        if name=="LOOKUP":
            require((isinstance(a[0],dict) and isinstance(a[1],str)) or (isinstance(a[0],(tuple,list)) and type(a[1]) is int),"请用名称查状态或用序号查列表。")
        if name=="STORE":require(type(a[1]) is str and NAME.fullmatch(a[1]),"局部变量名称无效。")
        if name in ("STATUS","SPEND_STATUS","STATUS_COUNT","STATUS_ACTIVE"):
            require(kind_of(a[0])=="character" or (a[0] is None and name in WORDS),"状态操作需要角色。")
            vm.stack[-n+1]=status_name(self,a[1])
        if name in ("SHIELD","SHIELD_COUNT"):require(a[1] in SHIELD_FIELDS,"未知护盾类型。")
        if name in ("ROUND_TRIGGER_COUNT","RECORD_ROUND_TRIGGER"):
            require(a[0] is self.actor,"仅能读写当前角色的触发记录。")
            vm.stack[-1]=state_key(self,a[1])
        if name=="ZONE_CARDS":require(a[0] is self.actor.player and a[1] in ("draw","hand","discard"),"只能读取自己的牌区。")
        if name in MUTATE:
            if name.startswith("DIE_") or name in ("SET_DIE_STATE","REPEAT_DIE","REROLL_DIE"):kind="die"
            elif name.startswith("SKILL_") or name in ("SET_SKILL_STATE","NEGATE_SKILL"):kind="card"
            elif name in ("DRAW","NEXT_TURN_COST"):kind="player"
            else:kind="character"
            require(a[0] is self.actor.player if kind=="player" else kind_of(a[0])==kind,"操作对象不匹配 · "+name)
            if name.startswith("SET_"):
                vm.stack[-2]=state_key(self,a[1])
                require(scalar(a[2]) or kind_of(a[2]) in ("die","card","character"),"只能存简单值或实例。")
                vm.stack[-1]=limits.own_state(self,a[0],a[2])
            elif "amount" in OPERANDS[OpCode[name]]:
                amount=a[OPERANDS[OpCode[name]].index("amount")]
                require(type(amount) is int and abs(amount)<=1000000,"效果数量需要整数。")
                if name=="DRAW":require(0<=amount<=128,"抽牌范围为 0 至 128。")
                if name=="SPEND_STATUS":require(amount>=0,"消耗量不能为负。")
            if name=="DAMAGE":
                require(a[2] in ("normal","pierce","concept") and a[3] in (None,"none","slash","pierce","blunt"),"请检查伤害等级和攻击类型。")
            limits.before(self,name,a)
        if name=="SCHEDULE_EFFECT":
            require(a[0] is self.actor and kind_of(a[1])=="character" and type(a[2]) is dict and
                    type(a[3]) is ScheduleTerms and type(a[4]) is list and len(a[4])==1 and callable(a[4][0]),"预约格式错误。")
            require(all(scalar(v) for v in a[2].values()),"预约只能捕获简单值。")
            limits.before(self,name,a)

    def wrap(self,node,fn,index):
        name=op_name(node)
        def step(vm):
            self.steps+=1
            require(self.steps<=8192 and len(vm.stack)<=128,"栈程序达到执行上限。")
            limits.turn(self).charge("stack_steps",65536)
            if name:self.args(name,vm)
            if isinstance(node,ScheduledProgram):
                vm.push([lambda c: Guard(c,self.entry,Native(node.program,self.native.damage,False)).run()])
            elif isinstance(node,OpCode):vm.execute_op(node)
            elif callable(fn):fn(vm)
            else:vm.push(fn)
            if vm.stack:
                value=vm.stack[-1]
                if type(value) in (float,int):require(scalar_result(value),"数值超出范围。")
                if isinstance(value,dict) and not isinstance(node,CaptureValues):
                    # State dictionaries are snapshots filtered to the same namespace as PLScript.
                    prefix=self.state_key("State.x")[:-1]
                    vm.stack[-1]={k[len(prefix):]:v for k,v in value.items() if type(k) is str and k.startswith(prefix) and "." not in k[len(prefix):] and scalar(v)}
                if isinstance(value,(tuple,list)) and not isinstance(node,(ScheduledProgram,Program)):
                    require(len(value)<=256 and not any(isinstance(v,(list,dict,tuple)) for v in value),"不支持嵌套列表。")
            if self.trace is not None and len(self.trace)<80:
                title=name or ("$"+node.name if isinstance(node,Field) else "指令块" if isinstance(node,Program) else str(describe(node)))
                self.trace.append(dict(command=title,ran=True,pipeIndex=index,stack=[describe(v) for v in vm.stack[-12:]],depth=len(vm.stack)))
        return step

    def run(self):
        from .program import run_program
        ctx=self.ctx
        if not self.actor.is_alive:return
        old=ctx.stack
        try:
            adjust=self.native.adjust
            require(not adjust or old and scalar_result(old[-1]),"当前没有可修正的结算值。")
            ctx.stack=[old[-1]] if adjust else []
            owner=ctx.executions[-1] if ctx.executions else None
            with limits.executing(self),ctx.binding(_program_damage_part=(owner,self.native.damage)):
                run_program(ctx,self.entry,self.native.program,guard=self)
            if adjust:
                require(len(ctx.stack)==1 and scalar_result(ctx.stack[-1]),"修正后必须留下一个数字。")
                old[-1]=ctx.stack[-1]
        except Exception as exc:
            if self.trace is not None:raise ValueError(f"第 {self.steps} 步 · {str(exc)[:160] or '执行失败'}") from exc
            self.report(exc)
        finally:ctx.stack=old
