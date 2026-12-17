"""Insert archived character examples into an existing Studio reference page."""
import json
from pathlib import Path


def examples(root):
    def walk(obj, path, labels, owner):
        if isinstance(obj, list):
            for n, value in enumerate(obj, 1):
                yield from walk(value, path + [str(n)], labels, owner)
        elif isinstance(obj, dict):
            op = obj.get("operation")
            if isinstance(op, dict) and "plscript" in op:
                code = op["plscript"]
                title = " · ".join(labels + ["词条 " + path[-1]])
                details = [obj["description"], "**触发时机**", obj["trigger"]]
                settings = {k: v for k, v in obj.items() if k not in ("description", "operation", "trigger")}
                if settings:
                    details += ["**词条配置**", json.dumps(settings, ensure_ascii=False)]
                if len(op) > 1:
                    details += ["**操作配置**", json.dumps({k:v for k,v in op.items() if k != "plscript"}, ensure_ascii=False)]
                details += ["**PLScript**", code]
                if "when" in settings or "subject" in settings or "scope" in settings:
                    details.append("触发条件或监听范围由外层词条提供。只复制管道不会带入这些设置。")
                yield dict(section=10, title=title, sub=owner + " · " + obj["trigger"],
                           tags=[owner], extra=doc["faction"], code=code, blocks=details,
                           loc=[p.name + "  /  " + " / ".join(path)])
                return
            for k, child in obj.items():
                if k in ("passive_skills", "skills", "dice", "faction_passives"):
                    kind = {"passive_skills":"被动", "skills":"技能", "dice":"骰子", "faction_passives":"阵营被动"}[k]
                    for i, part in enumerate(child, 1):
                        label = kind + str(i) + " " + (part.get("name", "") if isinstance(part, dict) else "")
                        yield from walk(part, path + [k, str(i)], labels + [label.strip()], owner)
                elif k == "forms":
                    for form, part in child.items():
                        yield from walk(part, path + [k, form], labels + [form], owner)
                else:
                    yield from walk(child, path + [k], labels, owner)

    for p in sorted((root / "_packs_legacy").glob("*_plscript.json")):
        doc = json.loads(p.read_text("utf-8-sig"))
        for char in doc["characters"]:
            yield from walk(char, [char["id"]], [], char["name"].removesuffix(" plscript"))
        yield from walk({"faction_passives":doc.get("faction_passives", [])}, [], [doc["faction"]], "阵营被动")


def render(root, page):
    page = page.replace("PLScript 操作数 / 角色操作总数", "按角色筛选，或搜索技能、触发时机和命令")
    marker = 'id="content">'
    left, tail = page.split(marker, 1)
    payload, right = tail.split("</script>", 1)
    data = json.loads(payload)
    lessons = list(examples(root))
    assert len(lessons) == 278 and sum(x["tags"] == ["阵营被动"] for x in lessons) == 2
    assert len({x["loc"][0] for x in lessons}) == len(lessons)
    data["sections"][10] = "词条实例"
    data["counts"]["10"] = len(lessons)
    entries = [e for e in data["entries"] if e["section"] != 10]
    for e in data["entries"]:
        if e["section"] != 10 or not e["extra"].endswith("_plscript"):
            continue
        code = iter(row["code"] for row in lessons if row["loc"][0].split("  /  ")[1].startswith(e["extra"] + " / "))
        blocks = [b for b in e["blocks"] if not b.startswith("阻滞在原版中")]
        for i, b in enumerate(blocks):
            if b.endswith(" · PLScript**"):
                blocks[i+2] = next(code)
        assert next(code, None) is None
        entries.append(dict(e, section=11, tags=["原版对照"], blocks=blocks))
    data["counts"]["11"] = sum(e["section"] == 11 for e in entries)
    for e in entries:
        if e["section"] == 11 and e["title"] in ("阅读实战改写", "如何使用词条实例"):
            e.update(title="如何使用词条实例", sub="11 名角色 · 278 条管道",
                     blocks=["打开「词条实例」，按角色或阵营被动筛选。也可以直接搜索技能名、状态或命令。",
                             "先在角色、技能或对应骰子上添加词条，选择列出的触发时机，再复制 PLScript 正文。",
                             "请留意词条配置中的条件、监听对象、次数和伤害标记。部分原生配置有权限要求。",
                             "这些复刻包已归档。实例保留了原卡文字，同一句说明可能由多条词条一起实现。"])
        if e["section"] == 11 and e["title"] == "Run":
            e.update(title="Run · 公共段实战", sub="创建、调用与复用", code="Run Gift",
                     blocks=["**从一条抽牌效果开始**",
                             "在左侧打开「公共段与选项」，点「新建公共段」。英文名填 Gift，PLScript 填下方正文，保存。",
                             "Operate Draw 1 | Operate Shield normal, 2 -> @S",
                             "在角色被动新建「回合开始时」词条，填写说明和以下主脚本。手牌达到三张时先抽一张牌，再获得两点护盾。",
                             "Get @S Status.HandCount | Run Gift If Val >= 3",
                             "**如何复用**",
                             "Run 调用时沿用当前词条的触发对象和变量。公共段正常结束后，继续执行调用处后面的管道。只要抽牌和护盾时，直接写下面这行即可。",
                             "Run Gift",
                             "编辑器内的定义随草稿保存。跨角色使用时，在卡包页保存账号公共段。自己的段直接写 Run Gift。若已转正且命名空间是 Demo，其他账号写 Run Demo.Gift。",
                             "**致命失衡时迎击**",
                             "在「技能」右侧点「＋额外技能」，命名为「破绽？逗逗你呀」，配好骰子。新建公共段 Counter，填写下方正文。",
                             "Get @S Status.SkillCards | Loop [List] -> Inst-Card | Get Inst-Card Status.OutOfCombat | Continue If Bool == False | Get Inst-Card Status.Name | Check Inst == \"破绽？逗逗你呀\" | True: | Operate SkillCopy Inst-Card -> @S | Log -> Inst-Copy | Operate InsertSkill respond_to_die -> Inst-Copy | Break | Check-End | Loop-End",
                             "在角色被动选择「单方面攻击前」即 before_one_sided_attack，监听对象为目标 target。主脚本如下。",
                             "Get @S Effect.FatalStagger | Run Counter If Val > 0",
                             "SkillCopy 读取技能卡并将副本交给自身，Log 将副本保存为 Inst-Copy，InsertSkill 使用副本应对当前攻击骰。仅处理单方面攻击，普通拼点不触发。需要检查是否成功时，紧接 InsertSkill 后写 Log -> Bool-OK。"])
    data["entries"] = entries + lessons
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return left + marker + encoded + "</script>" + right


if __name__ == "__main__":
    import sys
    source, destination = map(Path, sys.argv[1:])
    destination.write_bytes(render(Path.cwd(), source.read_text("utf8")).encode("utf8"))

