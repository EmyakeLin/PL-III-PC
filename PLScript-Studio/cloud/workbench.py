"""Accept the printed character fields only, with server-owned identities and normal publication checks."""
from copy import deepcopy
from .community import DICE, title, small_int, update_character
from .definitions import portable
from models.character import RANK_SKILL_COUNT, CharacterRank


def rows(value, low, high, label):
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise ValueError(f"{label}数量须为 {low} 至 {high}。")
    return value


def original(group, index):
    return group[index] if index < len(group) and type(group[index]) is dict else {}


def preserved(raw, source, fields, where):
    """Only a prior server revision can supply unsupported native data."""
    if type(raw) is not dict:
        raise ValueError(f"{where} · 需要对象。")
    extra = (raw.keys() | source.keys()) - fields
    if not extra:
        return {}
    import json
    # JSON comparison distinguishes True from 1 and nested program arguments.
    def encoded(obj):
        return json.dumps(obj, sort_keys=True, allow_nan=False)
    changed = [key for key in sorted(extra) if key not in source or key not in raw
               or encoded(source[key]) != encoded(raw[key])]
    if changed:
        raise ValueError(f"{where} · 社区不能添加、删除或更改原生字段 {', '.join(changed)}。请保留原稿。")
    return {k: deepcopy(source[k]) for k in extra}


def printed(text):
    from entry.effects import printed_damage
    if type(text) is not str or len(text) > 64:
        raise ValueError("印刷伤害应为简短文本。")
    part = printed_damage(text)
    if not part or not 0 <= part[0] <= 99999 or any(ord(c) < 32 for c in text):
        raise ValueError("请填写原生印刷伤害，数值范围为 0 至 99999。")
    return text


def entry_fields(raw, source, where):
    fields = {"trigger","subject","description","operation","studio_other","damage_part","turn_limit"}
    result = preserved(raw,source,fields,where)
    if "damage_part" in raw:
        from entry.effects import GRADE_RANK
        display = raw["damage_part"]
        if (type(display) is not dict or display.keys()-{"amount","grade","aoe"}
            or type(display.get("amount")) is not int or not 0 <= display["amount"] <= 99999
            or display.get("grade") not in GRADE_RANK or type(display.get("aoe",False)) is not bool):
            raise ValueError(f"{where} · 请检查 damage_part 的印刷数值、等级和群体标志。")
        result["damage_part"] = deepcopy(display)
    if "turn_limit" in raw:
        limit = raw["turn_limit"]
        if (type(limit) is not dict or set(limit) != {"key","count"}
            or type(limit["key"]) is not str or not limit["key"].isidentifier()
            or len(limit["key"]) > 64 or type(limit["count"]) is not int or not 1 <= limit["count"] <= 99999):
            raise ValueError(f"{where} · turn_limit 需要记录名称和正整数。")
        result["turn_limit"] = deepcopy(limit)
    return result


def entries(host, source=None, where="词条", *, on_die=False):
    items = []
    old = (source or {}).get("entries",[])
    for i,item in enumerate(rows(host["entries"], 0, 32, "同一位置的词条")):
        location = f"{where} / 第 {i+1} 条"
        if type(item) is str and on_die:
            try:
                items.append(printed(item))
            except ValueError as exc:
                raise ValueError(f"{location} · {exc}") from exc
            continue
        extra = entry_fields(item, original(old,i), location)
        op = item["operation"]
        if type(op) is dict and op.get("op")=="program":
            from entry.studio_stack import prepare
            prepare(op,item["trigger"])
        elif type(op) is not dict or not isinstance(op.get("plscript"), str) or set(op) - {"plscript", "damage_part", "runs", "choices"}:
            raise ValueError(f"{location} · 请选择 PLScript 或受限的原生栈。")
        portable({k: op[k] for k in ("runs","choices") if k in op})
        if len(op.get("plscript","")) > 8192 or type(op.get("damage_part", False)) is not bool:
            raise ValueError(f"{location} · 请检查脚本长度和伤害部分。")
        if "subject" in item:
            extra["subject"] = item["subject"]
        items.append(dict(extra, trigger=item["trigger"],
                          description=title(item["description"], 400), operation=op))
        if "studio_other" in item:
            other=item["studio_other"]
            if type(other) is not str or len(other)>16384:raise ValueError("备用草稿过长。")
            items[-1]["studio_other"]=other
    return items


def die(raw, source=None, where="骰子"):
    source = source or {}
    fields = {"type","level","entries","roll_max","multiplier","base_value","final_bonus","printed_text"}
    extra = preserved(raw,source,fields,where)
    if raw["type"] not in DICE:
        raise ValueError(f"{where} · 骰型无效。")
    data = dict(extra, type=raw["type"], level=small_int(raw["level"], 1, 6),
                entries=entries(raw,source,where,on_die=True))
    for k, minimum in (("roll_max",1), ("multiplier",0), ("base_value",-999), ("final_bonus",-999)):
        if k in raw:
            data[k] = small_int(raw[k], minimum, 9999)
    if "printed_text" in raw:
        data["printed_text"] = title(raw["printed_text"],400,True)
    return data


def passive(raw, source=None, where="阵营被动"):
    extra = preserved(raw,source or {},{"name","entries"},where)
    return dict(extra,name=title(raw["name"],32),entries=entries(raw,source,where))


def build(current, draft):
    rank = CharacterRank[draft["rank"]]
    identity = ("id","community","community_pack")
    fields = {*identity,"name","title","color","rank","max_hp","portrait","library","_studio","passive_skills","skills"}
    result = preserved(draft,current,fields,"角色")
    result.update({k:current[k] for k in identity})
    result["rank"] = rank.name
    update_character(result, {k:draft[k] for k in ("name", "title", "max_hp", "color")})
    if draft.get("portrait"):
        from .vectors import clean
        result["portrait"]=clean(draft["portrait"])
    elif "portrait" not in draft and current.get("portrait"):
        result["portrait"]=current["portrait"]
    local = portable(draft.get("library", draft.get("_studio",{})))
    if local:
        result["_studio"] = local
    result["passive_skills"] = [
        passive(p, original(current.get("passive_skills",[]),i), f"第 {i+1} 个角色被动")
        for i,p in enumerate(rows(draft["passive_skills"], 0, 32, "角色被动"))
    ]
    skills = result["skills"] = []
    for i, s in enumerate(rows(draft["skills"], 1, 32, "技能"), 1):
        old = original(current.get("skills", []), i-1)
        where = f"第 {i} 个技能"
        extra = preserved(s,old,{"id","name","cost","range_level","entries","dice","out_of_combat"},where)
        skill = dict(extra, id=f"{current['id']}_{i}", name=title(s["name"],32),
                     cost=small_int(s["cost"],0,30), range_level=small_int(s["range_level"],0,3),
                     entries=entries(s,old,where),
                     dice=[die(d,original(old.get("dice",[]),j),f"{where} / 第 {j+1} 骰")
                           for j,d in enumerate(rows(s["dice"], 1, 8, "每张技能的骰子"))])
        if type(s.get("out_of_combat", False)) is not bool:
            raise ValueError("额外技能标记无效。")
        if "out_of_combat" in s:
            skill["out_of_combat"] = s["out_of_combat"]
        skills.append(skill)
    if sum(not s.get("out_of_combat") for s in skills) != RANK_SKILL_COUNT[rank]:
        raise ValueError("常规技能数量与角色位阶不符。")
    return result


def preview_host(data):
    # Preview uses the attachment type, including dice that do not exist in the saved revision.
    host = data["host"]
    data["edit"].pop("id", None)
    data["edit"]["target"] = {
        "skill":"characters/0/skills/0", "dice":"characters/0/skills/0/dice/0",
        "passive":"characters/0/passive_skills/0"
    }[host]
    return {"characters":[{"passive_skills":[{"entries":[]}],
                           "skills":[{"entries":[], "dice":[{"entries":[]}]}]}]}
