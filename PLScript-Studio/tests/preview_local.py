"""Loopback-only, disposable Studio fixture. Never included in release archives."""
import argparse
import json
import secrets
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

parser=argparse.ArgumentParser()
parser.add_argument("stage",type=Path)
parser.add_argument("--check",action="store_true",help="Exercise the local HTTP transport, then exit")
parser.add_argument("--browser",action="store_true",help="Run isolated Studio import and trial checks in a local browser")
args=parser.parse_args()
stage=args.stage.resolve()
if not (stage/"flow-studio/plscript_ide/cloud.html").is_file():
    parser.error("请提供 --local 打印的构建目录。")
sys.path.insert(0,str(stage/"flow-studio"))
from plscript_ide.studio import Studio,sha
from plscript_ide.portal import server,Portal,BASE


def serve(directory):
    studio=Studio(directory/"demo.db")
    token=secrets.token_urlsafe(32)
    with studio.connect(True) as db:
        db.execute("INSERT INTO accounts VALUES(?,?,?,?,?)",(1,"LocalDemo",b"",b"",2))
        db.execute("INSERT INTO sessions VALUES(?,?,?)",(sha(token),1,int(time.time())+14400))
    def api(command,**fields):
        return studio.api(token,dict(command=command,**fields))
    pid=api("create_pack",name="本机试算")["id"]
    cid=api("create",id=pid,name="印刷与词条",rank="NORMAL",max_hp=100,color="#067961")["id"]
    char=api("workbench",pack=cid)["character"]
    for i, name in enumerate(["印刷 3 与附加伤害","群体穿甲","普通印刷"]):
        char["skills"][i]["name"]=name
    char["skills"][0]["dice"][0]["entries"]=["3",dict(trigger="on_dice_hit",subject="owner",
        description="命中时额外造成 2 点伤害",operation=dict(plscript="Operate Damage 2 -> @T"))]
    char["skills"][1]["dice"][0]["entries"]=["群体 2 穿甲"]
    char["skills"][2]["dice"][0]["entries"]=["3"]
    api("save_character",pack=cid,digest=1,draft=char)
    launch="/studio/local-"+secrets.token_urlsafe(24)
    class DemoPortal(Portal):
        def do_GET(self):
            if self.path==launch and self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}":
                self.redirect(BASE+"edit?character="+cid,
                              f"pls_session={token}; Path={BASE}; HttpOnly; SameSite=Strict")
            elif self.path.startswith(("/studio/login","/studio/callback")):
                self.send_error(404)
            else:
                super().do_GET()
    with server(studio,"http://127.0.0.1",0) as http:
        origin="http://127.0.0.1:"+str(http.server_port)
        studio.client=SimpleNamespace(issuer=origin)
        http.RequestHandlerClass=DemoPortal
        if args.browser:
            import subprocess
            other=api("create_pack",name="导入验证")["id"]
            dest=api("create",id=other,name="跨包",rank="NORMAL",max_hp=100,color="#067961")["id"]
            thread=threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            try:
                subprocess.run(["node",str(Path(__file__).with_name("source-draft.cjs"))],
                    input=json.dumps(dict(url=origin+"/pls"+launch,dest=dest,stage=str(stage))).encode(),
                    check=True,timeout=120)
            finally:
                http.shutdown()
                thread.join()
            return
        if args.check:
            from http.client import HTTPConnection
            thread=threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            try:
                def request(method,path,body=None,headers=None):
                    c=HTTPConnection("127.0.0.1",http.server_port,timeout=10)
                    c.request(method,path,body,headers or {})
                    r=c.getresponse()
                    data=r.read()
                    c.close()
                    return r,data
                r,_=request("GET","/pls"+launch)
                assert r.status==303
                cookie=r.getheader("Set-Cookie").split(";")[0]
                r,html=request("GET",r.getheader("Location"),headers={"Cookie":cookie})
                assert r.status==200 and b"function printedValue(" in html
                auth={"Cookie":cookie,"Origin":origin,"X-PLScript":"editor","Content-Type":"application/json"}
                r,data=request("POST",BASE+"api",json.dumps(dict(command="workbench",pack=cid)),auth)
                assert r.status==200 and json.loads(data)["character"]==char
                print("Local Studio HTML and HTTP workbench loaded.")
            finally:
                http.shutdown()
                thread.join()
            return
        print("仅供本地试算。关闭服务后临时草稿会清空，请先下载需要保留的备份。",flush=True)
        print(origin+"/pls"+launch,flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=stage) as tmp:
        serve(Path(tmp))
