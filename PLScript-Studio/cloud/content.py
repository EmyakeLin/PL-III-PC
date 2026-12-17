"""Draft and publish pack-level data once, independent of the number of characters."""
from copy import deepcopy
import json,re
from . import workbench, vectors, libraries, definitions, changes, drafts
from .community import title, small_int, validate, check_source
from . import contract_bridge as bridge
EFFECTS=bridge.definitions().status_rules

SCHEMA = """
CREATE TABLE IF NOT EXISTS studio_content(
 pack TEXT PRIMARY KEY REFERENCES packs, revision INTEGER NOT NULL, draft TEXT NOT NULL,
 live INTEGER, release TEXT);
CREATE TABLE IF NOT EXISTS studio_vectors(key TEXT PRIMARY KEY,svg TEXT NOT NULL);
"""
EMPTY = {"faction_passives":[{"name":"阵营被动","entries":[]}],"status_rules":{},"status_entries":{}}
COMMANDS = {"open_shared","save_shared","publish_shared"}


def encode(v):
    return json.dumps(v,ensure_ascii=False,allow_nan=False,separators=(",",":"))


def read(db,pid):
    row=db.execute("SELECT * FROM studio_content WHERE pack=?",(pid,)).fetchone()
    if not row: return dict(revision=0,data=deepcopy(EMPTY),live=0)
    return dict(revision=row["revision"],data=json.loads(row["draft"]),live=row["live"] or 0)


def describe(db,pid):
    row=db.execute("SELECT revision,live FROM studio_content WHERE pack=?",(pid,)).fetchone()
    return dict(revision=row[0],live=row[1] or 0) if row else dict(revision=0,live=0)


def rules(raw, *, artwork=True):
    if not isinstance(raw,dict) or len(raw)>64: raise ValueError("一个卡包最多 64 种自定义状态。")
    result={}
    for name,r in raw.items():
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,39}",name) or name in {*EFFECTS,"__proto__","constructor","prototype","HP","MaxHP","Shield","Speed"}:
            raise ValueError("状态名须为 1 至 40 个英文字母、数字或下划线，不能以数字开头或与内置效果重名。")
        if type(r) is not dict or r.keys()-{"cap","description","icon_svg","turn_end","per_stack"}:
            raise ValueError("请使用状态设置中支持的规则。")
        rule=dict(description=title(r.get("description",""),400,True))
        if r.get("cap") is not None: rule["cap"]=small_int(r["cap"],1,999999)
        if r.get("turn_end") is True: rule["turn_end"]=True
        if r.get("per_stack"):
            modifiers=r["per_stack"]
            if type(modifiers) is not dict or modifiers.keys()-{"speed","final_score"}:
                raise ValueError("只支持每层速度和最终点数修正。")
            rule["per_stack"]={k:small_int(v,-999,999) for k,v in modifiers.items() if v}
        if artwork and r.get("icon_svg"): rule["icon_svg"]=vectors.clean(r["icon_svg"],icon=True)
        result[name]=rule
    return result


def known(doc,names):
    for spec,path,_ in work_catalog(doc).values():
        bridge.bind(spec,names,owner=bridge.host_type(path))


def work_catalog(doc):
    from .workspace import catalog
    return catalog(doc,branches=False)[0]


def build(draft,book,current=None, *, publish=False):
    current=current or EMPTY
    protected=workbench.preserved(draft,current,{"faction_passives","status_rules","status_entries","_studio"},"卡包共用")
    team=workbench.rows(draft["faction_passives"],1,1,"阵营被动")[0]
    names=rules(draft["status_rules"])
    entries=draft["status_entries"]
    if type(entries) is not dict or entries.keys()-names.keys():
        raise ValueError("状态词条缺少对应状态。")
    obj={**protected,"faction_passives":[workbench.passive(team,current["faction_passives"][0])],
         "status_rules":names,"status_entries":{n:workbench.entries({"entries":group},{"entries":current["status_entries"].get(n,[])},f"状态 {n}") for n,group in entries.items() if group}}
    local=definitions.portable(draft.get("_studio",{}))
    if local: obj["_studio"]=local
    if len(encode(obj).encode())>1572864: raise ValueError("卡包共用内容最多 1.5 MiB。")
    resolved=check_shared(obj,book)
    return resolved if publish else obj


def check_shared(data,book):
    doc={k:v for k,v in data.items() if k in ("faction_passives","status_entries")}
    resolved=validate(doc,publish=False,book=book,custom=data["status_rules"])
    from entry.entry import Entry
    for spec,_,_ in work_catalog(resolved).values():
        Entry.from_spec(None,bridge.bind(spec,data["status_rules"],owner="Character"))
    for spec,_,_ in work_catalog(resolved).values():spec.pop("studio_other",None)
    resolved["status_rules"]=data["status_rules"]
    return resolved


def require_revision(current,requested):
    if type(requested) is not int or current["revision"]!=requested:
        from .studio import Conflict
        raise Conflict("共用内容已在其他页面修改，请保留草稿并重新打开。")


def save(db,pid,d,book,messages):
    current=read(db,pid)
    require_revision(current,d.get("shared_revision"))
    data=drafts.shared(current["data"],d["shared"],messages)
    drafts.advise(messages,lambda:build(data,book,released(db,pid)))
    if encode(data)==encode(current["data"]): return current["revision"]
    rev=current["revision"]+1
    db.execute("""INSERT INTO studio_content(pack,revision,draft) VALUES(?,?,?)
      ON CONFLICT(pack) DO UPDATE SET revision=excluded.revision,draft=excluded.draft""",(pid,rev,encode(data)))
    return rev


def character_check(char,book,pid,db,publish=False):
    # Drafts are editable JSON, never a trusted source of native fields.
    original=db.execute("SELECT data FROM revisions WHERE cid=? AND revision=1",(char["id"],)).fetchone()
    char=workbench.build(json.loads(original[0]),char)
    char.pop("_studio",None)
    doc={k:v for k,v in char.items() if k!="portrait"}
    checked=validate(doc,publish=publish,book=book,custom=read(db,pid)["data"]["status_rules"])
    if char.get("portrait"): checked["portrait"]=char["portrait"]
    return checked


def package(pid,name,characters,data):
    # Names in authored PLScript stay readable. Only engine identifiers get a namespace.
    def scoped(n): return bridge.scoped(pid,n)
    obj=dict(faction=name,characters=[],status_rules={},status_entries={},turn_end_statuses=[])
    obj["faction_passives"]=[p for p in data["faction_passives"] if p["entries"]]
    for n,rule in data["status_rules"].items():
        r=dict(rule,studio_pack=pid,studio_title=n)
        if r.pop("turn_end",False): obj["turn_end_statuses"].append(scoped(n))
        svg=r.pop("icon_svg",None)
        if svg: r["studio_icon"]=vectors.path(svg)
        obj["status_rules"][scoped(n)]=r
    for n,group in data["status_entries"].items():
        obj["status_entries"][scoped(n)]=[dict(e,status_name=scoped(n)) for e in group]
    for raw in characters:
        c=dict(raw)
        c.pop("_studio",None)
        art=c.pop("portrait",None)
        if art: c["studio_sprite"]=vectors.path(art)
        obj["characters"].append(c)
    from .studio import Snapshot
    obj=deepcopy(obj)
    for spec,path,_ in work_catalog(obj).values():
        spec.pop("studio_other",None)
        if spec["operation"].get("op")=="program":spec["studio_stack"]=True
        spec.update(bridge.bind(spec,data["status_rules"],pid,bridge.host_type(path)))
    return Snapshot("community_"+pid+".json",encode(obj))


def published(db):
    groups={}
    for r in db.execute("""SELECT p.id,p.name,coalesce(f.data,r.data) AS data FROM characters c
          JOIN packs p ON p.id=c.pack JOIN revisions r ON r.cid=c.id AND r.revision=c.live
          LEFT JOIN releases f ON f.cid=c.id AND f.revision=c.live
          WHERE p.state='approved' AND c.id NOT IN (SELECT cid FROM archived_characters) ORDER BY c.id"""):
        groups.setdefault((r["id"],r["name"]),[]).append(json.loads(r["data"]))
    return tuple(package(pid,name,chars,released(db,pid)) for (pid,name),chars in groups.items())


def released(db,pid):
    row=db.execute("SELECT release FROM studio_content WHERE pack=?",(pid,)).fetchone()
    return json.loads(row[0]) if row and row[0] else deepcopy(EMPTY)


def prepare(db,pid,name,char,d,book):
    from loader import load_characters_from_packs
    current=read(db,pid)
    if current["revision"] or "shared_revision" in d:
        require_revision(current,d.get("shared_revision"))
    changed=current["revision"]!=current["live"]
    if not changed and not char: raise ValueError("没有待发布的共用改动。")
    baseline=released(db,pid)
    data=build(current["data"],book,baseline,publish=True) if changed else baseline
    chars=[json.loads(row[0]) for row in db.execute("""SELECT coalesce(f.data,r.data) FROM characters c
        JOIN revisions r ON r.cid=c.id AND r.revision=c.live LEFT JOIN releases f ON f.cid=c.id AND f.revision=c.live
        WHERE c.pack=? AND c.id!=? AND c.id NOT IN (SELECT cid FROM archived_characters)""",(pid,char.get("id","")))]
    if char: chars.append(char)
    if not chars: raise ValueError("请先发布一个角色，共用内容会一起发布。")
    for c in chars: known({"characters":[c]},data["status_rules"])
    load_characters_from_packs(extra_packs=(package(pid,name,chars,data),))
    proposal=dict(char)
    if changed: proposal["_shared_proposal"]={"revision":current["revision"],"data":data}
    return encode(proposal)


def accept(db,c):
    doc=json.loads(c["proposal"])
    common=doc.pop("_shared_proposal",None)
    if common:
        vectors.retain(db,common["data"])
        db.execute("UPDATE studio_content SET live=?,release=? WHERE pack=?",
                   (common["revision"],encode(common["data"]),c["pack"]))
    if c["cid"]:
        vectors.retain(db,doc)
        db.execute("INSERT OR REPLACE INTO releases VALUES(?,?,?)",(c["cid"],c["revision"],encode(doc)))
        db.execute("UPDATE characters SET live=? WHERE id=?",(c["revision"],c["cid"]))
    changes.mark(db,c["pack"])


def review_documents(db,c,previous):
    before=json.loads(previous[0]) if previous else {}
    after=json.loads(c["proposal"]) if c["proposal"] else {}
    if "_shared_proposal" in after:
        before["_shared_proposal"]={"revision":describe(db,c["pack"])["live"],"data":released(db,c["pack"])}
    images=[]
    def summarize(obj,side):
        def replace(d,k,title):
            if k not in d: return
            svg=d[k]
            images.append({"title":side+" · "+title,"svg":svg})
            d[k]=vectors.key(svg)[:16]
        replace(obj,"portrait","角色 SVG")
        for n,r in obj.get("_shared_proposal",{}).get("data",{}).get("status_rules",{}).items():
            replace(r,"icon_svg",n)
    summarize(before,"当前")
    summarize(after,"送审")
    return encode(before),encode(after),images


def trial_listeners(group,name):
    """Empty editor slots have no callback. Validate every nonempty body as usual."""
    rows=[]
    label=f"试算状态 {name}"
    for entry in workbench.rows(group,0,32,label):
        op=drafts.mapping(entry,label).get("operation",{})
        if isinstance(op,dict):
            if not op or (op.get("op")=="program" and op.get("code")==[]):
                continue
            if isinstance(op.get("plscript"),str) and not op["plscript"].strip():
                continue
        if not (entry.get("description") or "").strip():
            entry=dict(entry,description=label)
        rows.append(entry)
    return workbench.entries({"entries":rows},where=label)


def trial_fixture(d,book):
    """Supply only validated printed data and the pack's scoped status listeners."""
    raw=d.get("fixture",{})
    if type(raw) is not dict or raw.keys()-{"skill","index","status_entries"}:
        raise ValueError("请检查试算技能和状态词条。")
    shape={}
    skill=raw.get("skill")
    if skill is not None:
        if type(skill) is not dict or skill.keys()-{"name","cost","range_level","dice"}:
            raise ValueError("请检查试算技能。")
        dice=[workbench.die(v,where=f"试算第 {i+1} 骰")
              for i,v in enumerate(workbench.rows(skill["dice"],1,8,"试算骰子"))]
        if any(type(e) is not str for face in dice for e in face["entries"]):
            raise ValueError("试算技能只接受印刷骰面。")
        shape["skill"]=dict(name=title(skill.get("name",""),32,True) or "试算技能",cost=small_int(skill["cost"],0,30),
                            range_level=small_int(skill["range_level"],0,3),dice=dice)
        shape["index"]=small_int(raw.get("index",0),0,len(dice)-1)
    entries=raw.get("status_entries",{})
    custom=d["_trial_rules"]
    if type(entries) is not dict or entries.keys()-custom.keys():
        raise ValueError("状态试算需要已登记的卡包效果。")
    if entries:
        checked={name:trial_listeners(group,name) for name,group in entries.items()}
        shared=check_shared(dict(faction_passives=[],status_entries=checked,status_rules=custom),book)
        shape["status_entries"]=json.loads(package("trial","Trial",[],shared).data)["status_entries"]
    return shape


def trial(d,book):
    d["_trial_rules"]=rules(d.get("custom_rules",{}),artwork=False)
    workbench.preview_host(d)
    d["_trial_fixture"]=trial_fixture(d,book) if d["command"]!="check" else {}
    if "hit" in d["edit"]:
        return bridge.trial_hit(d,book)
    if "program" in d["edit"]:
        from .community import validate_entry
        from .preview import preview
        from entry.studio_stack import prepare
        e=d["edit"]
        op=dict(op="program",code=e["program"],damage_part=e.get("damage_part",False))
        spec=dict(trigger=e["trigger"],subject=e["subject"],description=e.get("desc") or "试算",operation=op,studio_stack=True)
        validate_entry(spec)
        if d["command"]=="check":return {"steps":len(prepare(op,spec["trigger"]).program.instructions)}
        if d["command"]!="run":raise ValueError("请使用原生栈试算。")
        return preview(spec,e["target"],d.get("inputs",{}),community=True,custom=d["_trial_rules"],fixture=d["_trial_fixture"])
    check_source(d["edit"])
    return bridge.trial(d,book)


def handle(studio,db,u,d,now):
    from .studio import Denied,toolbox
    pid=d["id"]
    row=db.execute("SELECT name FROM packs WHERE id=? AND owner=? AND state='approved'",(pid,u["id"])).fetchone()
    if not row: raise Denied("只能操作自己已通过审批的卡包。")
    book=libraries.listed(db,u["id"])
    cmd=d["command"]
    current=read(db,pid)
    if cmd=="open_shared":
        return dict(faction=row["name"],shared=current,book=book,info=toolbox())
    if cmd=="publish_shared":
        proposal=prepare(db,pid,row["name"],{},d,book)
        return changes.submit(db,studio.quota_key(db,u),u,d,pid,now,proposal=proposal)
    if cmd=="save_shared":
        messages=[]
        rev=save(db,pid,d,book,messages)
        db.execute("INSERT INTO audit VALUES(?,?,?,?)",(u["id"],cmd,pid,now))
        return {"shared_revision":rev,"warnings":messages}
    require_revision(current,d.get("shared_revision"))
    return trial(d,book)
