"""Run against an isolated portal database and the actual game/roster loader."""
from copy import deepcopy
from pathlib import Path
import json,tempfile,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/".plscript-release/cloud-workbench"))
from plscript_ide.studio import Studio,sha,Conflict,Denied,Busy
from plscript_ide.vectors import clean
from loader import load_characters_from_packs
from player.player import Player
from game import Game
from battle_ui.match import roster_art
from battle_ui.status_icons import discover_status_visuals

def expect(exc,f):
    try:f()
    except exc:return
    raise AssertionError(f"Expected {exc}")

svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M0 0L10 10" stroke="red"/></svg>'
def entry(src,t="on_turn_start"):
    return dict(trigger=t,subject="owner",description="Test",operation=dict(plscript=src))

def run(root):
    s=Studio(root/"test.db")
    with s.connect(True) as db:
        for i in (1,2):
            db.execute("INSERT INTO accounts VALUES(?,?,?,?,?)",(i,"User"+str(i),b"",b"",2 if i==1 else 1))
            db.execute("INSERT INTO sessions VALUES(?,?,?)",(sha(str(i)),i,int(time.time())+3600))
    def api(cmd,who=1,**kw):return s.api(str(who),dict(command=cmd,**kw))
    for bad in ['<svg><script/></svg>', '<svg><image href="remote"/></svg>', '<svg onload="event"/>',
                '<svg><rect fill="url(http://example.org)"/></svg>', '<svg><foreignObject/></svg>']:
        expect(ValueError,lambda:clean(bad))
    packs=[]
    for who in (1,2):
        pid=api("create_pack",who,name="Same name")["id"]
        init=api("open_shared",who,id=pid)
        shared=init["shared"]["data"]
        assert not init["shared"]["revision"]
        shared["faction_passives"][0]["entries"]=[entry("Apply Effect.Ember +2 -> @S","on_battle_start")]
        shared["status_rules"]["Ember"]=dict(description="Count",cap=who+2,icon_svg=svg,per_stack={"speed":1})
        shared["status_entries"]["Ember"]=[entry("Get @S Effect.Ember | Operate Shield Val")]
        expect(Denied,lambda:api("save_shared",3-who,id=pid,shared=shared,shared_revision=0))
        assert api("save_shared",who,id=pid,shared=shared,shared_revision=0)["shared_revision"]==1
        expect(Conflict,lambda:api("save_shared",who,id=pid,shared=shared,shared_revision=0))
        result=api("run",who,id=pid,shared_revision=1,host="passive",custom_rules=shared["status_rules"],
                   edit=dict(line="Apply Effect.Ember +8 -> @S | Log",trigger="on_turn_start",subject="owner"),inputs={})
        assert result["trace"][-1]["values"]["Val"]==who+2,result
        cid=api("create",who,id=pid,rank="NORMAL",max_hp=12,color="#889966",name="Unit"+str(who))["id"]
        raw=api("workbench",who,pack=cid)["character"]
        raw["portrait"]=svg
        raw["skills"][0]["entries"]=[entry("Apply Effect.Ember +3 -> @T","on_skill_use")]
        api("save_character",who,pack=cid,digest=1,draft=raw,shared_revision=1)
        with s.connect() as db:
            if who==1:assert not db.execute("SELECT key FROM studio_vectors").fetchone()
        assert api("publish",who,pack=cid,digest=2,shared_revision=1)["state"]=="direct"
        packs.append((pid,cid,shared))
    loaded=s.published()
    assert len(loaded)==2
    pool={c["id"]:c for c in load_characters_from_packs(extra_packs=loaded)}
    left,right=[pool[c] for p,c,data in packs]
    official=next(c for c in pool.values() if not c.get("community"))
    a,b=Player(1,"A"),Player(2,"B")
    g=Game([a,b])
    # Two different authors may use identical display names. A pack passive only fires once per side.
    extra=dict(left,id="ally",name="ally",skills=[])
    g.deploy_rosters([[left,right,extra],[dict(official,id="base",skills=[],passive_skills=[],faction_passives=[])]])
    x,y,z=a.characters
    hour=[f"Ember〔{pid}〕" for pid,_,_ in packs]
    assert x.statuses.get(hour[0])==2 and y.statuses.get(hour[1])==2 and not z.statuses.get(hour[0]),(x.statuses,y.statuses,z.statuses)
    holder=b.characters[0]
    holder.add_status(hour[0],10)
    holder.add_status(hour[1],1)
    assert holder.statuses[hour[0]]==3 and holder.statuses[hour[1]]==1
    g.context.dispatch_pipeline("on_turn_start",source=None,target=None,side=None)
    assert holder.shield==4 and x.shield==2 and y.shield==2,(holder.shield,x.shield,y.shield)
    assert roster_art(pool)[1][left["id"]].startswith("/pls/studio/art/")
    assert discover_status_visuals(pool)[hour[0]]["icon_url"].startswith("/pls/studio/art/")
    from plscript_ide.portal import server
    from http.client import HTTPConnection
    import threading
    s.client=None
    with server(s,"http://127.0.0.1",0) as h:
        thread=threading.Thread(target=h.serve_forever,daemon=True)
        thread.start()
        try:
            for path,status in [(roster_art(pool)[1][left["id"]],200),("/pls/studio/art/"+"0"*64+".svg",404)]:
                conn=HTTPConnection("127.0.0.1",h.server_port,timeout=4)
                conn.request("GET",path)
                response=conn.getresponse()
                body=response.read()
                assert response.status==status,(path,response.status,body[:48])
                if status==200:
                    assert response.getheader("Content-Type").startswith("image/svg+xml") and b"<svg" in body
                    assert "sandbox" in response.getheader("Content-Security-Policy")
                conn.close()
        finally:
            h.shutdown()
            thread.join()
    pid,cid,shared=packs[0]
    shared["status_rules"]["Ember"]["cap"]=6
    api("save_shared",id=pid,shared_revision=1,shared=shared)
    proposal=api("publish_shared",id=pid,shared_revision=2)
    assert proposal["state"]=="pending"
    assert s.published()==loaded
    shared["status_rules"]["Ember"]["cap"]=9
    api("save_shared",id=pid,shared_revision=2,shared=shared)
    change_id=api("me")["packs"][0]["change"]["id"]
    diff=api("change_detail",2,id=change_id)
    assert '"cap": 6' in diff["diff"] and len(diff["images"])==2
    api("review_change",2,id=change_id,approve=True)
    active=next(json.loads(p.data) for p in s.published() if pid in p.name)
    assert active["status_rules"][hour[0]]["cap"]==6
    assert holder.status_cap(hour[0])==3
    expect(Busy,lambda:api("publish_shared",id=pid,shared_revision=3))
    assert api("open_shared",id=pid)["shared"]["data"]["status_rules"]["Ember"]["cap"]==9
    print("OK: two namespaces, skill, faction, stack cap, opposing status, artwork, trial, frozen review, throttle, existing room")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:run(Path(tmp))
