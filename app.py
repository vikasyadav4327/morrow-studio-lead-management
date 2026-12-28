"""Morrow local-only portfolio demo: Python standard library + SQLite."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import uuid

ROOT = Path(__file__).resolve().parent
SERVICES = ("Garden design", "Planting design", "Seasonal care")
SPACES = ("Garden / yard", "Courtyard / patio", "Terrace / balcony", "Other outdoor space")
BUDGETS = ("Under £2,000", "£2,000–£5,000", "£5,000–£15,000", "£15,000+", "Not decided")
STATUSES = ("New", "In review", "Consultation planned", "Closed")
MAX_BODY = 8192

class APIError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message

def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def clean(value, field, limit, *, required=True):
    if not isinstance(value, str):
        raise APIError(400, f"{field} must be text.")
    value = value.strip()
    if (required and not value) or len(value) > limit:
        raise APIError(400, f"{field} must contain {'1–' if required else 'up to '}{limit} characters.")
    if any(ord(c)<32 and c not in "\n\t" or 0xD800<=ord(c)<=0xDFFF or 0xFDD0<=ord(c)<=0xFDEF or (ord(c)&0xFFFF) in (0xFFFE,0xFFFF) for c in value):
        raise APIError(400, f"{field} contains unsupported characters.")
    return value

def enum(value, values, field):
    if value not in values:
        raise APIError(400, f"Choose a valid {field}.")
    return value

def lead_input(payload):
    if not isinstance(payload, dict) or set(payload) != {"name","email","service","space","budget","brief","request_key"}:
        raise APIError(400, "Request fields are incomplete or unexpected.")
    email = clean(payload["email"], "Email", 120).lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._+-]{0,80}@example\.invalid", email):
        raise APIError(400,"Use a fictional address ending in @example.invalid.")
    key = clean(payload["request_key"], "Request key", 80)
    try: key = str(uuid.UUID(key))
    except ValueError: raise APIError(400,"Request key must be a UUID.") from None
    return {"name":clean(payload["name"],"Name",80),"email":email,
            "service":enum(payload["service"],SERVICES,"service"),
            "space":enum(payload["space"],SPACES,"space"),
            "budget":enum(payload["budget"],BUDGETS,"budget"),
            "brief":clean(payload["brief"],"Project brief",600,required=False),
            "request_key":key}

def change_input(data):
    if not isinstance(data,dict) or set(data)!={"revision","status","note"}:
        raise APIError(400,"Send revision, status and note.")
    rev=data["revision"]
    if type(rev) is not int or rev < 1:
        raise APIError(400,"Revision must be a positive integer.")
    return rev,enum(data["status"],STATUSES,"status"),clean(data["note"],"Follow-up note",600,required=False)

class Store:
    def __init__(self,path,seed=True):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS leads(
              id INTEGER PRIMARY KEY AUTOINCREMENT,request_key TEXT NOT NULL UNIQUE, fingerprint TEXT NOT NULL,
              name TEXT NOT NULL,email TEXT NOT NULL,service TEXT NOT NULL,space TEXT NOT NULL,budget TEXT NOT NULL,
              brief TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('New','In review','Consultation planned','Closed')),
              revision INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS events(
              id INTEGER PRIMARY KEY AUTOINCREMENT,lead_id INTEGER NOT NULL REFERENCES leads(id),
              at TEXT NOT NULL,kind TEXT NOT NULL,note TEXT NOT NULL)""")
            first = db.execute("SELECT value FROM meta WHERE key='initialized'").fetchone()
            if not first:
                if seed:self.seed(db)
                db.execute("INSERT INTO meta VALUES('initialized','1')")
    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as db:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except:
                db.rollback()
                raise
    @contextmanager
    def read(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as db:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN")
            try:
                yield db
            finally:db.rollback()
    @staticmethod
    def seed(db):
        entries=[
          ("Jordan Example","Garden design","Garden / yard","£5,000–£15,000","A sheltered garden with naturalistic planting.","New","2026-05-08T09:15:00+00:00",""),
          ("Riley Example","Planting design","Courtyard / patio","£2,000–£5,000","A courtyard refresh around a stone terrace.","In review","2026-05-07T14:10:00+00:00","Review shade and planting requirements."),
          ("Morgan Example","Garden design","Garden / yard","£15,000+","A long garden with a secluded seating area.","Consultation planned","2026-05-06T10:30:00+00:00","Demo consultation planned; prepare scope questions."),
          ("Avery Example","Seasonal care","Garden / yard","Under £2,000","Seasonal pruning and border care.","New","2026-05-05T11:40:00+00:00",""),
          ("Casey Example","Planting design","Terrace / balcony","Under £2,000","Wind-tolerant container planting.","Closed","2026-05-04T13:20:00+00:00","Fictional brief closed."),
          ("Taylor Example","Garden design","Courtyard / patio","Not decided","A small courtyard with privacy planting.","In review","2026-05-03T15:20:00+00:00","Clarify project budget."),
        ]
        for i,(name,service,space,budget,brief,status,at,note) in enumerate(entries,1):
            cur=db.execute("INSERT INTO leads(request_key,fingerprint,name,email,service,space,budget,brief,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (str(uuid.UUID(int=i)), "seed",name,f"demo{i}@example.invalid",service,space,budget,brief,status,at,at))
            db.execute("INSERT INTO events(lead_id,at,kind,note) VALUES(?,?,?,?)",(cur.lastrowid,at,"Inquiry received","Fictional demonstration record."))
            if note: db.execute("INSERT INTO events(lead_id,at,kind,note) VALUES(?,?,?,?)",(cur.lastrowid,at,status,note))
    def create(self,data):
        lead=lead_input(data)
        key=lead.pop("request_key")
        fingerprint=hashlib.sha256(json.dumps(lead,sort_keys=True,ensure_ascii=True).encode()).hexdigest()
        with self.transaction() as db:
            old=db.execute("SELECT id,fingerprint FROM leads WHERE request_key=?",(key,)).fetchone()
            if old:
                if old["fingerprint"]!=fingerprint:raise APIError(409,"This request key belongs to a different brief. Start a new inquiry.")
                return {"id":old["id"],"replayed":True}
            now=utcnow()
            cur=db.execute("INSERT INTO leads(request_key,fingerprint,name,email,service,space,budget,brief,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (key,fingerprint,lead["name"],lead["email"],lead["service"],lead["space"],lead["budget"],lead["brief"],"New",now,now))
            db.execute("INSERT INTO events(lead_id,at,kind,note) VALUES(?,?,?,?)",(cur.lastrowid,now,"Inquiry received","Saved locally. No external message sent."))
            return {"id":cur.lastrowid,"replayed":False}
    def list(self):
        with self.read() as db:
            rows=[dict(r) for r in db.execute("SELECT id,name,email,service,space,budget,brief,status,revision,created_at,updated_at FROM leads ORDER BY updated_at DESC,id DESC")]
        counts={status:sum(r["status"]==status for r in rows) for status in STATUSES}
        return {"leads":rows,"metrics":{"total":len(rows),"active":len(rows)-counts["Closed"],"by_status":counts,
          "by_service":{s:sum(r["service"]==s for r in rows) for s in SERVICES}}}
    def detail(self,lead_id):
        with self.read() as db:
            r=db.execute("SELECT id,name,email,service,space,budget,brief,status,revision,created_at,updated_at FROM leads WHERE id=?",(lead_id,)).fetchone()
            if not r:raise APIError(404,"Inquiry not found.")
            return {**dict(r),"events":[dict(e) for e in db.execute("SELECT at,kind,note FROM events WHERE lead_id=? ORDER BY id DESC",(lead_id,))]}
    def change(self,lead_id,data):
        rev,status,note=change_input(data)
        with self.transaction() as db:
            r=db.execute("SELECT revision,status FROM leads WHERE id=?",(lead_id,)).fetchone()
            if not r:raise APIError(404,"Inquiry not found.")
            if r["revision"]!=rev:raise APIError(409,"This inquiry changed in another tab. Reload before saving.")
            if r["status"]==status and not note:raise APIError(400,"Choose a new status or add a follow-up note.")
            at=utcnow()
            db.execute("UPDATE leads SET status=?,revision=revision+1,updated_at=? WHERE id=? AND revision=?",(status,at,lead_id,rev))
            kind=status if r["status"]!=status else "Follow-up note"
            db.execute("INSERT INTO events(lead_id,at,kind,note) VALUES(?,?,?,?)",(lead_id,at,kind,note))
        return self.detail(lead_id)

FILES={"/":("index.html","text/html; charset=utf-8"),"/admin":("admin.html","text/html; charset=utf-8"),
  "/style.css":("style.css","text/css; charset=utf-8"),"/app.js":("app.js","application/javascript; charset=utf-8"),
  "/admin.js":("admin.js","application/javascript; charset=utf-8"),"/assets/garden-hero.jpg":("assets/garden-hero.jpg","image/jpeg"),
  "/assets/planting-detail.jpg":("assets/planting-detail.jpg","image/jpeg"),"/assets/plan.svg":("assets/plan.svg","image/svg+xml"),
  "/assets/mark.svg":("assets/mark.svg","image/svg+xml")}

def handler(store):
 class Handler(BaseHTTPRequestHandler):
    def send_bytes(self,status,content,ctype):
        self.send_response(status);self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self'; connect-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers();self.wfile.write(content)
    def response(self,status,data):
        self.send_bytes(status,json.dumps(data,ensure_ascii=True).encode(),"application/json; charset=utf-8")
    def fail(self,err):self.response(err.status,{"error":err.message})
    def local(self):
        if self.headers.get("Host") not in {f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}:
            raise APIError(403,"Use the local loopback address.")
    def read_json(self):
        origin=self.headers.get("Origin")
        if origin and origin not in {f"http://127.0.0.1:{self.server.server_port}",f"http://localhost:{self.server.server_port}"}:
            raise APIError(403,"External origins are not permitted.")
        if self.headers.get("Content-Type","").split(";")[0].strip()!="application/json":
            raise APIError(415,"Send application/json.")
        try:n=int(self.headers.get("Content-Length","0"))
        except ValueError:raise APIError(400,"Invalid content length.") from None
        if not 1<=n<=MAX_BODY:raise APIError(413,"Request body exceeds the demo limit.")
        def unique_keys(pairs):
            value = {}
            for key,item in pairs:
                if key in value:
                    raise ValueError("Duplicate JSON key")
                value[key]=item
            return value
        def reject_constant(value):
            raise ValueError("Non-standard JSON numeric constant")
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"),object_pairs_hook=unique_keys,parse_constant=reject_constant)
        except (UnicodeError,ValueError,RecursionError):
            raise APIError(400,"Invalid JSON body.") from None
    def do_GET(self):
        try:
            self.local();p=urlsplit(self.path).path
            if p in FILES:
                filename,ctype=FILES[p];self.send_bytes(200,(ROOT/filename).read_bytes(),ctype)
            elif p=="/api/leads":self.response(200,store.list())
            elif re.fullmatch(r"/api/leads/[1-9][0-9]{0,9}",p):self.response(200,store.detail(int(p.rsplit("/",1)[1])))
            else:raise APIError(404,"Page not found.")
        except APIError as e:self.fail(e)
        except (sqlite3.Error,OSError):self.response(503,{"error":"Local data or assets are unavailable."})
    def do_POST(self):
        try:
            self.local();p=urlsplit(self.path).path
            if p=="/api/leads":
                value=store.create(self.read_json());self.response(200 if value["replayed"] else 201,value)
            elif re.fullmatch(r"/api/leads/[1-9][0-9]{0,9}",p):
                self.response(200,store.change(int(p.rsplit("/",1)[1]),self.read_json()))
            else:raise APIError(404,"Endpoint not found.")
        except APIError as e:self.fail(e)
        except sqlite3.Error:self.response(503,{"error":"Local database unavailable; retry the same request."})
 return Handler

def run(port,path,seed):
    store=Store(path,seed)
    server=ThreadingHTTPServer(("127.0.0.1",port),handler(store))
    print(f"Morrow local: http://127.0.0.1:{server.server_port}/  |  admin /admin",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--port",type=int,default=8767)
    p.add_argument("--db",type=Path,default=ROOT/"data"/"morrow.sqlite3")
    p.add_argument("--empty",action="store_true",help="Create new database without sample records (never deletes existing data).")
    args=p.parse_args();run(args.port,args.db,not args.empty)
