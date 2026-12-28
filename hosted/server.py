"""Public fictional demo. Reuses the tested transactional SQLite Store from app.py."""
from __future__ import annotations
import argparse, json, os, re, secrets, sqlite3, sys, tempfile, threading, time
from collections import deque
from contextlib import contextmanager
from http.cookies import SimpleCookie, CookieError
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from app import Store, APIError, FILES, handler, lead_input, change_input
HERE=Path(__file__).resolve().parent
NAMES={"Taylor Example":"taylor@example.invalid","Jamie Sample":"jamie@example.invalid","Alex Demo":"alex@example.invalid"}
BRIEFS={"Layered planting and a quiet seating area.","Make a small courtyard easier to maintain.","Plan seasonal interest and container planting."}
NOTES={"","Clarify scope and budget.","Prepare example design options.","Review consultation next steps."}
SESSION_TTL=1800
MAX_SESSIONS=100
MAX_LEADS=30
MAX_REVISION=20
MAX_WRITES=35
COOKIE="morrow_demo"
class Sessions:
    def __init__(self,root):
        self.root=Path(root); self.entries={};self.lock=threading.RLock();self.new=deque()
    @contextmanager
    def acquire(self,token,allow_new):
        with self.lock:
            now=time.monotonic()
            for key,e in list(self.entries.items()):
                if now>=e["expires"] and not e["busy"]:
                    e["path"].unlink(missing_ok=True);self.entries.pop(key)
            while self.new and now-self.new[0]>60:self.new.popleft()
            e=self.entries.get(token)
            if e is None or now>=e["expires"]:
                if not allow_new:raise APIError(401,"Demo session expired. Reload the page to start a new sample workspace.")
                if len(self.entries)>=MAX_SESSIONS or len(self.new)>=25:raise APIError(429,"Demo is busy. Please retry in a minute.")
                token=secrets.token_hex(32);p=self.root/(token+".sqlite3")
                e={"path":p,"store":Store(p),"expires":now+SESSION_TTL,"busy":0,"writes":deque(),"requests":deque(),"lock":threading.RLock()}
                self.entries[token]=e;self.new.append(now);fresh=True
            else:fresh=False
            if len(e["requests"])>=180:
                while e["requests"] and now-e["requests"][0]>60:e["requests"].popleft()
                if len(e["requests"])>=180:raise APIError(429,"Demo request limit reached. Try again shortly.")
            e["requests"].append(now);e["busy"]+=1
        try:
            with e["lock"]:yield token,e,fresh
        finally:
            with self.lock:e["busy"]-=1
    @staticmethod
    def count_write(e):
        now=time.monotonic();q=e["writes"]
        while q and now-q[0]>60:q.popleft()
        if len(q)>=MAX_WRITES:raise APIError(429,"Demo write limit reached. Try again shortly.")
        q.append(now)
class BoundedServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,*args):self.slots=threading.BoundedSemaphore(24);super().__init__(*args)
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:self.slots.release()
def make_handler(sessions,host,origin,secure):
    class Hosted(handler(None)):
        protocol_version="HTTP/1.0"
        def setup(self):
            super().setup();self.connection.settimeout(10);self.cookie=None
        def log_message(self,*args):pass
        def send_bytes(self,status,content,ctype):
            self.send_response(status);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(content)))
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","no-referrer");self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=()")
            self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self'; connect-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            if secure:self.send_header("Strict-Transport-Security","max-age=31536000")
            if self.cookie:self.send_header("Set-Cookie",f"{COOKIE}={self.cookie}; Path=/; Max-Age={SESSION_TTL}; HttpOnly; SameSite=Strict"+("; Secure" if secure else ""))
            self.end_headers();self.wfile.write(content)
        def check(self,post=False,public_page=False):
            if self.headers.get("Host")!=host:raise APIError(403,"Unrecognized host.")
            if secure and self.headers.get("X-Forwarded-Proto")!="https":raise APIError(403,"HTTPS required.")
            fetch=self.headers.get("Sec-Fetch-Site")
            if fetch not in {None,"same-origin","none"} and not (public_page and not post and self.headers.get("Sec-Fetch-Mode")=="navigate" and self.headers.get("Sec-Fetch-Dest")=="document"):raise APIError(403,"Cross-origin requests are not allowed.")
            if post and self.headers.get("Origin")!=origin:raise APIError(403,"Same-origin HTTPS request required.")
            if not post and self.headers.get("Origin") not in {None,origin}:raise APIError(403,"External origin.")
        def token(self):
            try:
                c=SimpleCookie();c.load(self.headers.get("Cookie",""));v=c[COOKIE].value if COOKIE in c else ""
                return v if re.fullmatch(r"[a-f0-9]{64}",v) else ""
            except CookieError:return ""
        def payload(self):
            if self.headers.get("Transfer-Encoding"):raise APIError(400,"Unsupported transfer encoding.")
            if len(self.headers.get_all("Content-Length",[]))!=1:raise APIError(400,"A single content length is required.")
            if self.headers.get("Content-Type","").split(";")[0].strip()!="application/json":raise APIError(415,"Send application/json.")
            try:n=int(self.headers.get("Content-Length","0"))
            except ValueError:raise APIError(400,"Invalid content length.") from None
            if not 1<=n<=2048:raise APIError(413,"Request body exceeds demo limit.")
            def unique(pairs):
                d={}
                for k,v in pairs:
                    if k in d:raise ValueError("Duplicate JSON key")
                    d[k]=v
                return d
            def reject(s):raise ValueError("Invalid numeric constant")
            try:return json.loads(self.rfile.read(n).decode("utf-8"),object_pairs_hook=unique,parse_constant=reject)
            except (UnicodeError,ValueError,RecursionError):raise APIError(400,"Invalid JSON body.") from None
        def guarded(self,post=False):
            p=urlsplit(self.path).path
            if p=="/healthz" and not post:self.response(200,{"status":"ok"});return
            self.check(post,p in {"/","/admin"})
            if not post and p in FILES:
                filename,ctype=FILES[p]
                if p in {"/","/admin"}:
                    with sessions.acquire(self.token(),True) as (token,e,fresh):
                        if fresh:self.cookie=token
                        self.send_bytes(200,(HERE/filename).read_bytes(),ctype)
                else:self.send_bytes(200,((HERE if filename.endswith((".css",".js")) else ROOT)/filename).read_bytes(),ctype)
                return
            if p!="/api/leads" and not re.fullmatch(r"/api/leads/[1-9][0-9]{0,9}",p):raise APIError(404,"Page not found.")
            with sessions.acquire(self.token(),False) as (_,e,_fresh):
                store=e["store"]
                ident=None if p=="/api/leads" else int(p.rsplit("/",1)[1])
                if not post:self.response(200,store.list() if ident is None else store.detail(ident));return
                sessions.count_write(e);data=self.payload()
                if ident is None:
                    data=lead_input(data)
                    if NAMES.get(data["name"])!=data["email"] or data["brief"] not in BRIEFS:raise APIError(400,"Choose predefined fictional example details.")
                    if store.list()["metrics"]["total"]>=MAX_LEADS:raise APIError(429,"Demo sample limit reached.")
                    result=store.create(data);self.response(200 if result["replayed"] else 201,result)
                else:
                    rev,status,note=change_input(data)
                    if note not in NOTES:raise APIError(400,"Choose a predefined fictional note.")
                    if rev>=MAX_REVISION:raise APIError(429,"Demo revision limit reached.")
                    self.response(200,store.change(ident,data))
        def dispatch(self,post=False):
            try:self.guarded(post)
            except APIError as e:self.fail(e)
            except (TypeError,ValueError,RecursionError):self.response(400,{"error":"Invalid demo request."})
            except (sqlite3.Error,OSError):self.response(503,{"error":"Demo temporarily unavailable."})
        def do_GET(self):self.dispatch()
        def do_POST(self):self.dispatch(True)
    return Hosted
def run(test=False,port=0):
    if test:
        bind="127.0.0.1";secure=False
    else:
        bind="0.0.0.0";secure=True;port=int(os.environ["PORT"])
        host=os.environ.get("MORROW_PUBLIC_HOST") or os.environ.get("RENDER_EXTERNAL_HOSTNAME","")
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.onrender\.com",host):raise SystemExit("Configure the exact Render onrender.com public hostname.")
    with tempfile.TemporaryDirectory(prefix="morrow-public-demo-") as d:
        server=BoundedServer((bind,port),None)
        if test:host=f"127.0.0.1:{server.server_port}"
        origin=("https" if secure else "http")+"://"+host
        server.RequestHandlerClass=make_handler(Sessions(d),host,origin,secure)
        print(f"Morrow hosted demo: {origin}/",flush=True)
        try:server.serve_forever()
        finally:server.server_close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--local-test",action="store_true");p.add_argument("--port",type=int,default=0);a=p.parse_args()
    run(a.local_test,a.port)
