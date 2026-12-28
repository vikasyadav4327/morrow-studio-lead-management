"""Local API/SQLite acceptance tests; no external connections."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
import json
import sys
import tempfile
import threading
import unittest
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Store, handler, ThreadingHTTPServer, APIError, SERVICES, SPACES, BUDGETS

def sample(**overrides):
    return dict(name="Alex Example",email="alex@example.invalid",service=SERVICES[0],space=SPACES[0],budget=BUDGETS[0],brief="A fictional brief.",request_key=str(uuid4()),**{}) | overrides

class API(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"morrow.sqlite3"
        self.store=Store(self.path)
        self.s=ThreadingHTTPServer(("127.0.0.1",0),handler(self.store))
        self.t=threading.Thread(target=self.s.serve_forever,daemon=True);self.t.start()
    def tearDown(self):
        self.s.shutdown();self.s.server_close();self.t.join()
        self.temp.cleanup()
    def req(self,method,path,data=None,headers=None,raw=None):
        conn=HTTPConnection("127.0.0.1",self.s.server_port,timeout=10)
        try:
            h={"Content-Type":"application/json"} if data is not None or raw is not None else {}
            h.update(headers or {})
            conn.request(method,path,body=raw if raw is not None else (json.dumps(data) if data is not None else None),headers=h)
            r=conn.getresponse();result=r.read()
            return r.status,json.loads(result) if "json" in r.getheader("Content-Type","") else result
        finally:conn.close()
    def test_seed_reconciles_and_not_duplicated(self):
        status,res=self.req("GET","/api/leads")
        self.assertEqual(status,200);self.assertEqual(res["metrics"]["total"],6)
        self.assertEqual(res["metrics"]["active"],5)
        self.assertEqual(res["metrics"]["by_status"],{"New":2,"In review":2,"Consultation planned":1,"Closed":1})
        self.assertEqual(res["metrics"]["by_service"],{"Garden design":3,"Planting design":2,"Seasonal care":1})
        self.assertEqual(Store(self.path).list()["metrics"]["total"],6)
    def test_create_persists_and_initial_event(self):
        status,data=self.req("POST","/api/leads",sample(brief="<script>fictional</script>"))
        self.assertEqual(status,201);self.assertEqual(data["id"],7)
        old=Store(self.path).detail(data["id"]);self.assertEqual(old["status"],"New");self.assertEqual(old["revision"],1)
        self.assertEqual(old["brief"],"<script>fictional</script>");self.assertEqual(len(old["events"]),1)
        self.assertEqual(self.req("GET","/api/leads")[1]["metrics"]["total"],7)
    def test_idempotent_same_and_conflicting_request(self):
        a=sample();first=self.req("POST","/api/leads",a)
        replay=self.req("POST","/api/leads",a)
        self.assertEqual(first[0],201);self.assertEqual(replay,(200,{"id":first[1]["id"],"replayed":True}))
        self.assertEqual(self.req("POST","/api/leads",a|{"brief":"Edited"})[0],409)
        self.assertEqual(self.req("GET","/api/leads")[1]["metrics"]["total"],7)
    def test_concurrent_same_key(self):
        a=sample()
        with ThreadPoolExecutor(max_workers=2) as pool:
            out=list(pool.map(lambda _:self.req("POST","/api/leads",a),range(2)))
        self.assertEqual(sorted(x[0] for x in out),[200,201]);self.assertEqual(out[0][1]["id"],out[1][1]["id"])
    def test_field_validation_does_not_insert(self):
        for data in [sample(name="   "),sample(email="sample@example.com"),sample(service="Other"),sample(brief="x"*601),sample(name="Maker\ufffe"),sample(name="X\u0000"),sample(request_key="abc"),sample(name=2),sample(space=None),sample(extra="x")]:
            with self.subTest(data=data):self.assertEqual(self.req("POST","/api/leads",data)[0],400)
        self.assertEqual(self.store.list()["metrics"]["total"],6)
    def test_malformed_body_and_origin(self):
        self.assertEqual(self.req("POST","/api/leads",raw=b"{")[0],400)
        self.assertEqual(self.req("POST","/api/leads",raw=b"\xff")[0],400)
        self.assertEqual(self.req("POST","/api/leads",sample(),headers={"Content-Type":"text/plain"})[0],415)
        self.assertEqual(self.req("POST","/api/leads",sample(),headers={"Origin":"https://outside.invalid"})[0],403)
        self.assertEqual(self.req("POST","/api/leads",raw=b"x"*8193)[0],413)
    def test_ambiguous_or_deep_json_is_rejected(self):
        for body in [b'{"name":"first","name":"second"}', b'{"value":NaN}', b'['*1100+b']'*1100]:
            with self.subTest(body=body[:50]):
                self.assertEqual(self.req("POST","/api/leads",raw=body)[0],400)
        self.assertEqual(self.store.list()["metrics"]["total"],6)
    def test_local_host_guard_and_private_files(self):
        self.assertEqual(self.req("GET","/",headers={"Host":"outside.invalid"})[0],403)
        self.assertEqual(self.req("GET","/app.py")[0],404)
        self.assertEqual(self.req("GET","/data/morrow.sqlite3")[0],404)
        self.assertEqual(self.req("GET","/api/leads/999")[0],404)
    def test_update_status_and_note(self):
        status,lead=self.req("POST","/api/leads/1",{"revision":1,"status":"In review","note":"Fictional scope review."})
        self.assertEqual(status,200);self.assertEqual(lead["revision"],2);self.assertEqual(lead["status"],"In review")
        self.assertEqual(lead["events"][0]["note"],"Fictional scope review.")
        self.assertEqual(Store(self.path).detail(1)["revision"],2)
        self.assertEqual(self.store.list()["metrics"]["by_status"]["In review"],3)
    def test_stale_change_rejected_and_no_note_insert(self):
        self.assertEqual(self.req("POST","/api/leads/1",{"revision":1,"status":"In review","note":"One"})[0],200)
        self.assertEqual(self.req("POST","/api/leads/1",{"revision":1,"status":"Closed","note":"Stale"})[0],409)
        result=self.store.detail(1);self.assertEqual(result["status"],"In review");self.assertTrue(all(e["note"]!="Stale" for e in result["events"]))
    def test_concurrent_updates_one_conflict(self):
        def edit(i):return self.req("POST","/api/leads/1",{"revision":1,"status":"In review","note":str(i)})
        with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(edit,range(2)))
        self.assertEqual(sorted(x[0] for x in out),[200,409])
        self.assertEqual(self.store.detail(1)["revision"],2)
    def test_invalid_update_rejected(self):
        for d in [{"revision":True,"status":"Closed","note":""},{"revision":1,"status":"New","note":""},{"revision":1,"status":"Paid","note":""},{"revision":1,"status":"New","note":"x"*601}]:
            self.assertEqual(self.req("POST","/api/leads/1",d)[0],400)
        self.assertEqual(self.store.detail(1)["revision"],1)
    def test_empty_database_idempotent_init(self):
        path=Path(self.temp.name)/"empty.sqlite3";store=Store(path,False)
        self.assertEqual(store.list()["metrics"]["total"],0)
        self.assertEqual(Store(path,True).list()["metrics"]["total"],0)

if __name__=="__main__":unittest.main(verbosity=2)

