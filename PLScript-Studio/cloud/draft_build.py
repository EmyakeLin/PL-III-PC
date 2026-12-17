"""Install the draft paths into the pinned Studio host during the isolated build."""

from shutil import copyfile


def replace(path, pairs):
    text = path.read_text("utf8")
    for old, new in pairs:
        if text.count(old) != 1:
            raise RuntimeError(f"草稿模块构建位置不唯一：{path.name} · {old[:70]}")
        text = text.replace(old, new)
    compile(text, str(path), "exec")
    path.write_text(text, encoding="utf8", newline="\n")


def install(here, ide):
    copyfile(here / "drafts.py", ide / "drafts.py")
    replace(ide / "studio.py", [
        ("from . import workspace as ws", "from . import drafts\nfrom . import workspace as ws"),
        ('                    char.pop("_studio", None)\n', ""),
        ('                    if cmd == "save_character":',
         '                    messages = []\n                    if cmd == "save_character":'),
        ('content.save(db,row["pack"],d,book)', 'content.save(db,row["pack"],d,book,messages)'),
        ('char = workbench.build(char, d["draft"])', 'char = d["draft"]'),
        ('spec["description"] = title(change["description"], 400)', 'spec["description"] = change["description"]'),
        ('                        update_character(char, d)', '                        drafts.update_profile(char, d)'),
        ('                            check_source(edit)\n                            spec = ws.check_operation(edit, entries, book=book)',
         '                            spec = drafts.edit_entry(edit, entries)'),
        ('                    content.character_check(char,book,row["pack"],db)', '''                    char = drafts.character(json.loads(row["data"]), char, messages)
                    doc["characters"][0] = char
                    drafts.advise(messages, lambda: content.character_check(char,book,row["pack"],db,publish=True))'''),
        ('return {"id": cid, "revision": rev, "shared_revision":content.describe(db,row["pack"])["revision"]}',
         'return {"id": cid, "revision": rev, "shared_revision":content.describe(db,row["pack"])["revision"], "warnings":messages}'),
        ('return ws.describe_data(cid, str(rev), doc, hosted=True)\n            return {"id": cid or pid}',
         'return dict(ws.describe_data(cid, str(rev), doc, hosted=True),warnings=messages)\n            return {"id": cid or pid}'),
    ])
    # Private account segments must parse, but only the exact version submitted
    # for publication has to bind in the pack's own namespace.
    replace(ide / "libraries.py", [
        ('''        # A submitted pack must not pull in a different author's private code.
        from .contract_bridge import bind
        for key in runs:
            from .content import read
            bind(dict(operation=dict(plscript="Run "+key,runs=runs)),read(db,pid)["data"]["status_rules"],pid)''',
         '''        from .drafts import scripts
        scripts({"runs": runs}, "账号公共段", [])'''),
        ('        db.execute("UPDATE libraries SET proposal=draft', '''        from .contract_bridge import bind
        from .content import read, rules
        runs = json.loads(row["draft"])
        custom = rules(read(db, pid)["data"]["status_rules"])
        for key in runs:
            bind(dict(operation=dict(plscript="Run "+key, runs=runs)), custom, pid)
        db.execute("UPDATE libraries SET proposal=draft'''),
    ])
