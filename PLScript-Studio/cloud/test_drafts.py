"""Run against the isolated build with one private SQLite database."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import time

if __name__ == "__main__" and len(sys.argv) > 1:
    sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "flow-studio"))

from entry.pls.diagnostics import SyntaxIssue
from plscript_ide.studio import Studio, sha, Denied, Conflict
from loader import load_characters_from_packs


def rejected(error, action):
    try:
        action()
    except error:
        return
    raise AssertionError(f"Expected {error.__name__}")


def spec(source="", desc=""):
    return dict(description=desc, trigger="on_turn_start", subject="owner", operation=dict(plscript=source))


def run(directory):
    studio = Studio(directory / "test.sqlite3")
    with studio.connect(True) as db:
        for i in (1, 2):
            db.execute("INSERT INTO accounts VALUES(?,?,?,?,?)", (i, f"Test{i}", b"", b"", 2))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (sha(str(i)), i, int(time.time()) + 3600))

    def api(command, user=1, **kw):
        return studio.api(str(user), dict(command=command, **kw))

    def new(name):
        pid = api("create_pack", name=name)["id"]
        cid = api("create", id=pid, name="Tester", rank="NORMAL", max_hp=20, color="#123456")["id"]
        return pid, cid

    pid, cid = new("Source")
    start = api("workbench", pack=cid)
    raw = start["character"]
    shared = start["shared"]["data"]
    icon = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><circle cx="4" cy="4" r="3"/></svg>'
    shared["status_rules"] = {"Ash": dict(description="", icon_svg=icon), "Cloud": dict(description="")}
    shared["status_entries"] = {"Ash": [spec()], "Cloud": []}
    shared["_studio"] = dict(runs={"Later": "Run Pending"})
    first = api("save_shared", id=pid, shared_revision=0, shared=shared)
    assert first["shared_revision"] == 1 and first["warnings"]
    trial = dict(id=pid, host="passive", custom_rules=shared["status_rules"], shared_revision=1,
                 edit=dict(line="Apply Effect.Ash +2 -> @S",trigger="on_turn_start",subject="owner"), inputs={})
    listeners = [spec(), dict(spec(),operation={"op":"program","code":[]}), spec("Apply Effect.Energy +1 -> @S")]
    assert api("run", fixture={"status_entries":{"Ash":listeners}}, **deepcopy(trial))["trace"]
    assert listeners[-1]["description"] == ""
    listeners.append(spec("Apply Effect.Energy +1"))
    rejected(ValueError, lambda: api("run", fixture={"status_entries":{"Ash":listeners}}, **deepcopy(trial)))
    stored = api("open_shared", id=pid)["shared"]["data"]
    assert stored["status_entries"] == shared["status_entries"] and stored["status_rules"]["Ash"]["icon_svg"]
    assert "icon_svg" not in stored["status_rules"]["Cloud"]
    raw.update(name="", max_hp=0, portrait=None)
    raw["skills"][0]["entries"] = [spec("Apply Effect.Pending +1 -> @F"), spec("Run Missing")]
    raw["skills"][1]["dice"] = []
    raw["passive_skills"][0]["entries"] = [dict(spec(), operation=dict(op="program", code=[]))]
    assert api("save_character", pack=cid, digest=1, draft=raw, shared_revision=1)["warnings"]
    # A client has unpacked an editable backup into a different pack. Neither
    # the original identity nor lifecycle metadata may survive this import.
    backup = json.loads(json.dumps(api("workbench", pack=cid)))
    pid, cid = new("Target")
    base = api("workbench", pack=cid)
    draft = dict(backup["character"], owner=2, live=8, admin=2, revision=8, approved=True)
    common = backup["shared"]["data"]

    def save(doc, content, rev=1, version=0, user=1):
        return api("save_character", user, pack=cid, digest=rev, draft=doc, shared=content, shared_revision=version)

    rejected(Denied, lambda: save(draft, common, user=2))
    rejected(Conflict, lambda: save(draft, common, version=99))
    rejected(Conflict, lambda: save(draft, common, rev=99))
    rejected(ValueError, lambda: save(dict(draft, portrait="<svg><script/></svg>"), common))
    for place in ("character", "run", "choice", "stack", "status"):
        bad, data = deepcopy(draft), deepcopy(common)
        broken = "Apply Effect.Burn +2"
        if place == "character":
            bad["skills"][0]["entries"].append(spec(broken))
        if place == "run":
            data["_studio"]["runs"]["Later"] = broken
        if place == "choice":
            bad["_studio"] = {"choices": {"Menu": {"options": [{"then": {"plscript": broken}}]}}}
        if place == "stack":
            bad["passive_skills"][0]["entries"][0]["operation"]["code"] = [{"field": "$bad..field"}]
        if place == "status":
            data["status_entries"]["Ash"] = [spec(broken)]
        rejected(SyntaxIssue, lambda: save(bad, data))
        assert api("workbench", pack=cid) == base
    assert save(draft, common)["warnings"]
    opened = api("workbench", pack=cid)
    char = opened["character"]
    assert opened["shared"]["data"] == common
    assert char["community_pack"] == pid and char["id"] == cid and char["skills"][0]["id"] == cid + "_1"
    assert not char.keys() & {"owner", "live", "approved", "admin", "revision"}
    assert char["name"] == "" and char["max_hp"] == 0 and not char["skills"][1]["dice"]
    assert char["skills"][0]["entries"] == raw["skills"][0]["entries"]
    assert char["passive_skills"] == raw["passive_skills"]
    rejected(ValueError, lambda: api("publish", pack=cid, digest=2, shared_revision=1))
    assert not studio.published()
    # Fix the role alone first. A shared draft with an incomplete entry still cannot go live.
    fixed = base["character"]
    fixed["portrait"] = icon
    fixed["skills"][0]["entries"] = [spec("Apply Effect.Ash +1 -> @S", "获得灰烬")]
    api("save_character", pack=cid, digest=2, draft=fixed, shared_revision=1)
    rejected(ValueError, lambda: api("publish", pack=cid, digest=3, shared_revision=1))
    common["status_entries"]["Ash"] = [spec("Apply Effect.Energy +1 -> @S", "获得能源")]
    common["_studio"] = {}
    api("save_shared", id=pid, shared_revision=1, shared=common)
    assert api("publish", pack=cid, digest=3, shared_revision=2)["state"] == "direct"
    live = studio.published()
    loaded = next(c for c in load_characters_from_packs(extra_packs=live) if c["id"] == cid)
    assert f"Pack{pid}_Ash" in loaded["status_rules"]
    common["status_entries"]["Ash"] = [spec()]
    assert api("save_shared", id=pid, shared_revision=2, shared=common)["warnings"]
    rejected(ValueError, lambda: api("publish_shared", id=pid, shared_revision=3))
    common["status_entries"]["Ash"] = [spec("Apply Effect.Energy +2 -> @S", "版本二")]
    api("save_shared", id=pid, shared_revision=3, shared=common)
    assert api("publish_shared", id=pid, shared_revision=4)["state"] == "pending"
    change = next(p for p in api("me")["packs"] if p["id"] == pid)["change"]["id"]
    common["status_entries"]["Ash"] = [spec()]
    save(draft, common, 3, 4)
    assert studio.published() == live
    api("review_change", 2, id=change, approve=True)
    published = studio.published()[0].data
    assert "版本二" in published and "Pending" not in published
    assert api("workbench", pack=cid)["shared"]["data"] == common
    api("save_library", id=pid, version=0, runs={"Gift": "Run Missing"})
    rejected(ValueError, lambda: api("submit_library", id=pid, version=1))
    rejected(SyntaxIssue, lambda: api("save_library", id=pid, version=1, runs={"Gift": "Check True"}))
    assert "Gift" not in api("book", 2)["book"]
    print("Draft round trip, syntax, atomic failure, ownership, publication and frozen review OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        run(Path(temp))
