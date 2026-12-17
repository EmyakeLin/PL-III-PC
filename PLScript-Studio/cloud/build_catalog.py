"""Generate the authoring catalog from the exact native runtime being packaged."""
import json
import sys
from pathlib import Path

sys.path.insert(0,sys.argv[1])
from plscript_ide.contract_bridge import language, definitions
from entry.pls.native import Native
from entry.pls.binding import default_receiver


def catalog():
    runtime = language()
    scope = Native(definitions(),community=True).scope
    discovery=runtime["discovery"]
    lessons=Path(__file__).resolve().parents[1]/"src/data/event-sources.json"
    for lesson in json.loads(lessons.read_text("utf8")):
        key=lesson["keyword"]
        if key not in discovery["roots"] and key not in discovery["groups"]:
            raise ValueError(f"原生引用未注册 {key}")
        yield dict(lesson,forms=[["参考",t] for t in lesson["blocks"] if t.startswith(("Get ","Apply ","Set "))])
    for name,decl in discovery["actions"].items():
        params = [p["name"]+" ("+p["kind"]+")"+(" · "+"/".join(map(str,p["values"])) if p["values"] else "")
                  for p in decl["inputs"]]
        label = "、".join(params) or "无参数"
        usage = scope.usage(name)
        yield dict(keyword="Operate "+name, title=name, summary=label,
                   facts=[["接收对象",decl["owner"] or "无"],["回执",decl["result"] or "无"]],
                   forms=[["调用",usage.source]],example=usage.source if not usage.variables else "")
    for key,title in runtime["effects"].items():
        yield dict(keyword="Effect."+key,title=title,summary="原生状态效果",example=f"Get @S Effect.{key}")
    facts={}
    for model,table in discovery["fields"].items():
        for key,member in table.items():
            signature=("("+", ".join(member["args"])+") " if member["args"] else "")+member["result"]
            facts.setdefault(key,[]).append([model,signature+(" · 仅己方" if member["own"] else "")])
    for key,rows in sorted(facts.items()):
        receiver=next((default_receiver(model) for model,_ in rows
                       if default_receiver(model) and not discovery["fields"][model][key]["args"]),None)
        yield dict(keyword="Status."+key,title=key,summary="对象成员",facts=rows,
                   example=f"Get {receiver} Status.{key}" if receiver else "")
    for head,trigger in discovery["headers"].items():
        yield dict(keyword=head+":",title=trigger,summary="等待指定时机，再执行后续命令。")
    for cmd in runtime["words"]:
        if cmd[0].isupper() and "." not in cmd and " " not in cmd and cmd not in runtime["actions"]:
            yield dict(keyword=cmd,title=cmd,summary="PLScript 语法")


Path(sys.argv[2]).write_text(json.dumps(list(catalog()),ensure_ascii=False),encoding="utf8")
