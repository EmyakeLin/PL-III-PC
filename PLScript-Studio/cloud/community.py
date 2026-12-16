"""Only server-built character records can enter the public roster."""

import re

from entry.plscript.runtime import PIPELINES
from models.character import RANK_SKILL_COUNT, CharacterRank

from . import workspace as ws

TRIGGERS = ws.TRIGGERS
DICE = {"slash", "pierce", "blunt", "evade", "block"}


def title(value, limit=48, optional=False):
    if (
        not isinstance(value, str)
        or len(value) > limit
        or not value.strip()
        and not optional
        or re.search(r"[<>\x00-\x1f]", value)
    ):
        raise ValueError(f"请填写有效文字，最多 {limit} 个字符。")
    return value.strip()


def small_int(n, low, high):
    if type(n) != int or not low <= n <= high:
        raise ValueError(f"数值应为 {low} 至 {high} 的整数。")
    return n


def blank_character(cid, d):
    rank = CharacterRank[d["rank"]]
    char = {
        "id": cid,
        "community": True,
        "name": "",
        "title": "",
        "color": "#086c57",
        "rank": rank.name,
        "max_hp": 10,
        "passive_skills": [{"name": "被动", "entries": []}],
        "skills": [],
    }
    for i in range(RANK_SKILL_COUNT[rank]):
        char["skills"].append(
            {
                "id": f"{cid}_{i + 1}",
                "name": f"技能 {i + 1}",
                "cost": 1,
                "range_level": 0,
                "entries": [],
                "dice": [
                    {
                        "type": "slash",
                        "level": 3,
                        "entries": ["1"],
                    }
                ],
            }
        )
    update_character(char, d)
    return char


def update_character(char, d):
    char["name"] = title(d["name"], 24)
    char["title"] = title(d.get("title", ""), 48, True)
    char["max_hp"] = small_int(d["max_hp"], 1, 999)
    if not re.fullmatch("#[a-fA-F0-9]{6}", d["color"]):
        raise ValueError("角色颜色无效。")
    char["color"] = d["color"]
    if "skills" not in d:
        return
    for skill, incoming in zip(char["skills"], d["skills"], strict=True):
        skill["name"] = title(incoming["name"], 32)
        skill["cost"] = small_int(incoming["cost"], 0, 30)
        skill["range_level"] = small_int(incoming["range_level"], 0, 3)
        small_int(len(incoming["dice"]), 1, 8)
        new = []
        used = set()
        for die in incoming["dice"]:
            if die["type"] not in DICE:
                raise ValueError("请选择骰子类型。")
            original = die.get("original")
            entries = []
            if original is not None:
                small_int(original, 0, len(skill["dice"]) - 1)
                if original in used:
                    raise ValueError("骰子重复。")
                entries = skill["dice"][original]["entries"]
                used.add(original)
            new.append({"type": die["type"], "level": small_int(die["level"], 1, 6), "entries": entries})
        skill["dice"] = new


def check_source(edit):
    source = edit.get("line")
    if not isinstance(source, str) or len(source) > 8192:
        raise ValueError("请提供不超过 8192 字符的单行 PLScript。")


def validate_line(line):
    for step, guard, _ in line.steps:
        cmd = step[0]
        if cmd == "operate" and step[1] in ("Hit.Full", "Repeat", "Reroll"):
            if step[3] not in ("@D", "@T-D", "@O") and not step[3].startswith("Inst"):
                raise ValueError("追加命中、重复和重投需要指向骰子。")
        if cmd == "write" or (cmd == "apply" and any(v.startswith(("Turn.", "State.")) for v in step[1])):
            target = step[3]
            if target not in ("@D", "@S", "@C", "@O") and not target.startswith(("Inst", "List")):
                raise ValueError("只能写入所属角色、技能或骰子的私有状态。")
        if cmd in ("Before", "After") and " ".join(step) not in PIPELINES and step[1] != "Wound.Applied":
            raise ValueError("角色私有事件使用 On 等待。")
        if cmd in ("apply", "operate") and step[-1] and step[-1][1] > 8192:
            raise ValueError("预约偏移过大。")
        if cmd == "apply" and len(step[1]) > 128:
            raise ValueError("单节最多操作 128 个字段。")


def validate_entry(spec, custom=(), *, owner="dynamic"):

    from . import definitions

    if spec["trigger"] not in TRIGGERS or spec.get("subject", "owner") not in ws.SUBJECTS:
        raise ValueError("请选择已登记的触发时机和主体。")
    title(spec["description"], 400)
    op = spec["operation"]
    if op.get("op")=="program":
        from entry.studio_stack import prepare as stack
        stack(op,spec["trigger"])
        return
    if set(op) - {"plscript", "damage_part", "runs", "choices"} or type(op.get("damage_part", False)) != bool:
        raise ValueError("每个词条请选择 PLScript 或原生栈。")
    definitions.portable({k: op[k] for k in ("runs", "choices") if k in op})
    from .contract_bridge import bind
    bind(spec,custom,owner=owner)


def validate(char, publish=False, book=None, *, custom=()):
    import json
    from copy import deepcopy

    from .libraries import link

    char = deepcopy(char)
    entries, targets = ws.catalog({"characters": [char]}, branches=False)
    from .workbench import printed
    from .contract_bridge import host_type, bind
    printed_count = 0
    for host, path, labels in targets.values():
        for value in host.get("entries",[]):
            if isinstance(value,str):
                if path[-2] != "dice":
                    raise ValueError(" / ".join(labels)+" · 印刷伤害只能写在骰面。")
                printed(value)
                printed_count += 1
    if len(entries) + printed_count > 256 or any(len(host["entries"]) > 32 for host, _, _ in targets.values()):
        raise ValueError("每名角色最多 256 条，每个位置最多 32 条。")
    if len(json.dumps(char, ensure_ascii=False).encode()) > 524288:
        raise ValueError("每名角色最多 512 KiB。")
    if publish and not entries and not printed_count:
        raise ValueError("角色至少需要一个词条。")
    for spec, path, labels in entries.values():
        try:
            if book is not None:
                spec["operation"] = link(spec["operation"], book)
            if publish:spec.pop("studio_other",None)
            validate_entry(spec,custom,owner=host_type(path))
            if publish:
                # Construct the same Entry used in battle. A dummy battle cannot cover every legal event.
                from entry.entry import Entry

                Entry.from_spec(None, bind(spec,custom,owner=host_type(path)))
        except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RecursionError) as exc:
            raise ValueError(" / ".join(labels) + " · " + str(exc)) from exc
    if len(json.dumps(char, ensure_ascii=False).encode()) > 1048576:
        raise ValueError("引用展开后超过 1 MiB。")
    return char
