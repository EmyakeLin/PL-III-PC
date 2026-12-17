"""End-to-end fixture, using a private database and a loopback portal only."""
import contextlib, tempfile, time, threading, subprocess, os, sys, json
from pathlib import Path
from copy import deepcopy
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/".plscript-release/cloud-workbench"))
from plscript_ide.studio import Studio, sha, Conflict, Denied
from plscript_ide.portal import server


def expect(exc, f):
    try:
        f()
    except exc:
        return
    raise AssertionError(exc)


def run(directory):
    s = Studio(directory/"fixture.sqlite3")
    with s.connect(True) as db:
        for i,key in enumerate(["author","other"],1):
            db.execute("INSERT INTO accounts VALUES(?,?,?,?,?)",(i,key,b"",b"",2 if i==1 else 0))
            db.execute("INSERT INTO sessions VALUES(?,?,?)",(sha(key),i,int(time.time())+3600))
    def api(command,**payload):
        return s.api("author",dict(command=command,**payload))
    pid = api("create_pack",name="Workbench")["id"]
    cid = api("create",id=pid,name="Draft",rank="NORMAL",max_hp=19,color="#067961")["id"]
    def get():
        return api("workbench",pack=cid)
    original = get()
    expect(Denied, lambda:s.api("other",{"command":"workbench","pack":cid}))
    expect(Denied, lambda:s.api("other",{"command":"save_character","pack":cid,"digest":1,"draft":{}}))
    draft = deepcopy(original["character"])
    draft.update(name="Changed",community=False,community_pack="other",id="other",library={"runs":{"Gift":"Operate Draw 1"}})
    draft["passive_skills"][0]["entries"].append(dict(trigger="on_turn_start",description="Round",operation={"plscript":"Run Gift","runs":{"Gift":"Operate Draw 1"}}))
    draft["skills"][0]["dice"][0].update(roll_max=10,base_value=3,final_bonus=1,multiplier=2)
    draft["skills"][1]["dice"].append(dict(type="block",level=4,entries=[]))
    save=lambda doc:api("save_character",pack=cid,digest=1,draft=doc)
    incomplete=api("create",id=pid,name="Partial",rank="NORMAL",max_hp=19,color="#067961")["id"]
    bad=deepcopy(draft)
    bad["skills"][0]["entries"]=[{"description":"test","trigger":"on_skill_use","operation":{"op":"program"}}]
    for rev,doc in enumerate((bad,dict(draft,skills=[])),1):
        assert api("save_character",pack=incomplete,digest=rev,draft=doc)["warnings"]
        reopened=api("workbench",pack=incomplete)["character"]
        assert [s["entries"] for s in reopened["skills"]]==[s["entries"] for s in doc["skills"]]
        expect(ValueError,lambda:api("publish",pack=incomplete,digest=rev+1))
    assert not s.published()
    assert get()==original
    assert save(draft)["revision"]==2
    expect(Conflict,lambda:save(draft))
    stored=get()["character"]
    assert stored["community"] and stored["id"]==cid and stored["community_pack"]==pid
    assert stored["skills"][0]["dice"][0]["base_value"]==3 and len(stored["skills"][1]["dice"])==2
    assert api("publish",pack=cid,digest=2)["state"]=="direct"
    assert "_studio" not in json.loads(s.published()[0].data)["characters"][0]
    api("save_character",pack=cid,digest=2,draft=dict(draft,name="New draft"))
    assert api("publish",pack=cid,digest=3)["state"]=="pending"
    assert json.loads(s.published()[0].data)["characters"][0]["name"]=="Changed"
    for host in ["dice","skill","passive"]:
        result=api("run",pack=cid,digest=3,host=host,edit=dict(line="Operate Shield 2 | Log",trigger="on_dice_hit",subject="owner"),inputs={})
        assert result["trace"]
    print("Isolation, server validation, version conflict, publish/review, live snapshot and preview OK",flush=True)
    if "--browser" in sys.argv:
        from types import SimpleNamespace
        s.client = SimpleNamespace(issuer="http://127.0.0.1")
        with server(s,"http://127.0.0.1",0) as h:
            t=threading.Thread(target=h.serve_forever,daemon=True)
            t.start()
            try:
                subprocess.run(["node",str(HERE/"browser.cjs"),"http://127.0.0.1:"+str(h.server_port),cid],check=True,timeout=55)
            finally:h.shutdown()
        assert get()["revision"]>=4
        assert json.loads(s.published()[0].data)["characters"][0]["name"]=="Changed"


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:run(Path(tmp))
