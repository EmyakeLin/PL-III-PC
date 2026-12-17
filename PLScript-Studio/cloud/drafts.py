"""Private editor documents. Only rebuilt, strictly checked snapshots can be released."""

from copy import deepcopy
import json

from entry.pls.diagnostics import SyntaxIssue, check_stack_syntax, check_syntax
from . import vectors


def warn(messages, text):
    if len(messages) < 32 and text not in messages:
        messages.append(text[:400])


def advise(messages, check):
    """Attempt the publication check without ever using its output as the saved draft."""
    try:
        check()
    except (ValueError, LookupError, TypeError, AttributeError, ArithmeticError, RecursionError) as exc:
        warn(messages, f"发布前请检查 · {exc}")


def size(data, limit):
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(raw.encode()) > limit:
        raise ValueError("草稿超过存储上限，请精简内容后重试。")


def mapping(obj, where):
    if not isinstance(obj, dict):
        raise ValueError(f"{where}需要 JSON 对象。")
    return obj


def rows(group, where):
    if not isinstance(group, list):
        raise ValueError(f"{where}需要列表。")
    for i, item in enumerate(group, 1):
        label = f"{where} / 第 {i} 项"
        yield mapping(item, label), label


def syntax(check, value, where):
    try:
        check(value)
    except SyntaxIssue as exc:
        raise SyntaxIssue(f"{where} · {exc}") from exc


def scripts(op, where, messages):
    """Check authored source only. Literals, inactive text and metadata are not code."""
    mapping(op, where)
    if op.get("op") == "program":
        syntax(check_stack_syntax, op.get("code"), where)
        if not op.get("code"):
            warn(messages, f"{where} · 原生栈为空")
    if "plscript" in op:
        syntax(check_syntax, op["plscript"], where)
        if not (op["plscript"] or "").strip():
            warn(messages, f"{where} · 脚本为空")
    for name, line in mapping(op.get("runs", {}), where).items():
        syntax(check_syntax, line, f"{where} / 公共段 {name}")
    for name, menu in mapping(op.get("choices", {}), where).items():
        for option, location in rows(mapping(menu, where).get("options", []), f"{where} / 选单 {name}"):
            if "then" in option:
                scripts(option["then"], location, messages)


def entries(group, where, messages):
    if not isinstance(group, list):
        raise ValueError(f"{where}的词条需要列表。")
    for i, entry in enumerate(group, 1):
        if isinstance(entry, str):
            continue  # Printed text is checked with the die when publishing.
        location = f"{where} / 第 {i} 条"
        mapping(entry, location)
        if not (entry.get("description") or "").strip():
            warn(messages, f"{location} · 说明为空")
        scripts(entry.get("operation", {}), location, messages)


def private_data(raw):
    # A backup can travel between accounts. Neither approval nor ownership travels with it.
    reserved = {"owner", "account", "author", "admin", "approved", "state", "live", "release",
                "revision", "shared_revision", "proposal", "_shared_proposal"}
    data = deepcopy(mapping(raw, "草稿"))
    for key in reserved:
        data.pop(key, None)
    return data


def character(current, raw, messages):
    doc = private_data(raw)
    for key in ("id", "community", "community_pack"):
        doc[key] = current[key]
    for key in ("name", "title", "color", "max_hp", "rank", "passive_skills", "skills", "portrait"):
        if key not in doc and key in current:
            doc[key] = deepcopy(current[key])
    if not all(isinstance(doc.get(key), str) for key in ("name", "title", "color", "rank")):
        raise ValueError("角色名、称号、颜色和位阶需要文字。")
    if doc.get("portrait"):
        doc["portrait"] = vectors.clean(doc["portrait"])
    if "library" in doc:
        doc["_studio"] = doc.pop("library")
    scripts(doc.get("_studio", {}), "角色定义", messages)
    for page, label in rows(doc.get("passive_skills", []), "角色被动"):
        entries(page.get("entries", []), label, messages)
    for i, (page, label) in enumerate(rows(doc.get("skills", []), "技能"), 1):
        page["id"] = f"{current['id']}_{i}"
        entries(page.get("entries", []), label, messages)
        for die, name in rows(page.get("dice", []), label + " / 骰子"):
            entries(die.get("entries", []), name, messages)
    size({k: v for k, v in doc.items() if k != "portrait"}, 524288)
    return doc


def shared(current, raw, messages):
    doc = private_data(raw)
    for key in ("id", "community", "community_pack"):
        doc.pop(key, None)
    for key in ("faction_passives", "status_rules", "status_entries"):
        if key not in doc:
            doc[key] = deepcopy(current[key])
    scripts(doc.get("_studio", {}), "卡包定义", messages)
    for page, where in rows(doc["faction_passives"], "阵营被动"):
        entries(page.get("entries", []), where, messages)
    for name, rule in mapping(doc["status_rules"], "状态定义").items():
        mapping(rule, "状态 " + name)
        if rule.get("icon_svg"):
            rule["icon_svg"] = vectors.clean(rule["icon_svg"], icon=True)
    for name, group in mapping(doc["status_entries"], "状态词条").items():
        entries(group, "状态 " + name, messages)
    size(doc, 1572864)
    return doc


def edit_entry(edit, entries):
    """The compact editor sends an entry patch instead of the whole character."""
    entry = deepcopy(entries[edit["id"]][0]) if edit.get("id") else {}
    op = entry.setdefault("operation", {})
    op["plscript"] = edit["line"]
    if "library" in edit:
        for k in ("runs", "choices"):
            op.pop(k, None)
            if k in edit["library"]:
                op[k] = edit["library"][k]
    if not edit.get("id") or edit.get("metadata"):
        entry.update(trigger=edit.get("trigger", ""), subject=edit.get("subject", "owner"),
                     description=edit.get("desc", ""))
        if "damage_part" in edit:
            op["damage_part"] = edit["damage_part"]
    return entry


def update_profile(char, patch):
    """The profile form sends dice indexes to retain their existing entries."""
    for key in ("name", "title", "max_hp", "color"):
        if key in patch:
            char[key] = patch[key]
    if "skills" not in patch:
        return
    for old, skill in zip(char["skills"], patch["skills"], strict=True):
        for key in ("name", "cost", "range_level"):
            old[key] = skill[key]
        dice = []
        for incoming in skill["dice"]:
            index = incoming.get("original")
            if index is not None and (type(index) is not int or not 0 <= index < len(old["dice"])):
                raise ValueError("骰子位置已改变，请重新打开草稿。")
            die = deepcopy(old["dice"][index]) if index is not None else {"entries": []}
            die.update(type=incoming["type"], level=incoming["level"])
            dice.append(die)
        old["dice"] = dice
