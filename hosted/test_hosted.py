import http.client, json, tempfile, threading, unittest, uuid
from pathlib import Path
from server import BoundedServer, Sessions, make_handler
from app import BUDGETS
class HostedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.session=Sessions(cls.tmp.name)
        cls.server=BoundedServer(("127.0.0.1",0),None)
        cls.host="morrow-example.onrender.com"
        cls.origin="https://"+cls.host
        cls.server.RequestHandlerClass=make_handler(cls.session,cls.host,cls.origin,True)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.tmp.cleanup()
    def req(self,path="/",method="GET",cookie=None,data=None,headers=None,raw=None):
        h={"Host":self.host,"X-Forwarded-Proto":"https"}
        if cookie:h["Cookie"]=cookie
        if method=="POST":h.update({"Origin":self.origin,"Content-Type":"application/json"})
        if headers:h.update(headers)
        body=raw if raw is not None else json.dumps(data).encode() if data is not None else None
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            c.request(method,path,body,h);r=c.getresponse();b=r.read();return r.status,dict(r.getheaders()),json.loads(b) if r.getheader("Content-Type","").startswith("application/json") else b
        finally:c.close()
    def start(self):
        status,h,_=self.req(headers={"Sec-Fetch-Site":"cross-site","Sec-Fetch-Mode":"navigate","Sec-Fetch-Dest":"document"})
        self.assertEqual(status,200);cookie=h["Set-Cookie"]
        for x in ["HttpOnly","Secure","SameSite=Strict","Max-Age=1800"]:self.assertIn(x,cookie)
        return cookie.split(";")[0]
    def sample(self):
        return {"name":"Jamie Sample","email":"jamie@example.invalid","service":"Garden design","space":"Garden / yard","budget":BUDGETS[1],"brief":"Layered planting and a quiet seating area.","request_key":str(uuid.uuid4())}
    def test_two_sessions_isolate_records(self):
        a,b=self.start(),self.start();self.assertNotEqual(a,b)
        self.assertEqual(self.req("/api/leads",cookie=a)[2]["metrics"]["total"],6)
        payload=self.sample()
        status,_,created=self.req("/api/leads","POST",a,payload);self.assertEqual(status,201);i=created["id"]
        self.assertEqual(self.req("/api/leads","POST",a,payload)[0],200)
        self.assertEqual(self.req("/api/leads",cookie=b)[2]["metrics"]["total"],6)
        self.assertEqual(self.req(f"/api/leads/{i}",cookie=b)[0],404)
        self.assertEqual(self.req(f"/api/leads/{i}","POST",b,{"revision":1,"status":"Closed","note":""})[0],404)
        self.assertEqual(self.req(f"/api/leads/{i}","POST",a,{"revision":1,"status":"In review","note":"Clarify scope and budget."})[0],200)
        self.assertEqual(self.req(f"/api/leads/{i}","POST",a,{"revision":1,"status":"Closed","note":""})[0],409)
        self.assertEqual(self.req(f"/api/leads/{i}",cookie=a)[2]["revision"],2)
        # Existing IDs also isolated.
        self.assertEqual(self.req("/api/leads/1","POST",a,{"revision":1,"status":"Closed","note":""})[0],200)
        self.assertEqual(self.req("/api/leads/1",cookie=b)[2]["status"],"New")
    def test_origin_host_tls_and_cookie_guards(self):
        c=self.start();self.assertEqual(self.req("/api/leads")[0],401)
        self.assertEqual(self.req("/api/leads",cookie="morrow_demo="+"a"*64)[0],401)
        self.assertEqual(self.req("/api/leads",cookie=c,headers={"Host":"evil.invalid"})[0],403)
        self.assertEqual(self.req("/api/leads",cookie=c,headers={"X-Forwarded-Proto":"http"})[0],403)
        self.assertEqual(self.req("/api/leads","POST",c,self.sample(),{"Origin":"https://evil.invalid"})[0],403)
        self.assertEqual(self.req("/api/leads","POST",c,self.sample(),{"Origin":""})[0],403)
        self.assertEqual(self.req("/api/leads",cookie=c,headers={"Sec-Fetch-Site":"cross-site"})[0],403)
        self.assertEqual(self.req("/healthz",headers={"Host":"healthcheck"})[0],200)
    def test_fictional_only_and_malformed(self):
        c=self.start();d=self.sample();d["name"]="Real Personal Name"
        self.assertEqual(self.req("/api/leads","POST",c,d)[0],400)
        d=self.sample();d["brief"]="Private phone number";self.assertEqual(self.req("/api/leads","POST",c,d)[0],400)
        self.assertEqual(self.req("/api/leads/1","POST",c,{"revision":1,"status":"Closed","note":"Private personal detail"})[0],400)
        for raw in [b'{"a":1,"a":2}',b'{"a":NaN}',b'not json',b'['*1100+b']'*900]:
            self.assertEqual(self.req("/api/leads","POST",c,raw=raw)[0],400)
        self.assertEqual(self.req("/api/leads","POST",c,raw=b'x'*2049)[0],413)
        self.assertEqual(self.req("/app.py",cookie=c)[0],404)
        self.assertEqual(self.req("/hosted/server.py",cookie=c)[0],404)
    def test_expiry_and_rate_caps(self):
        c=self.start();k=c.split("=")[1];self.session.entries[k]["expires"]=0
        self.assertEqual(self.req("/api/leads",cookie=c)[0],401)
        c=self.start();k=c.split("=")[1];self.session.entries[k]["writes"].extend([__import__("time").monotonic()]*35)
        self.assertEqual(self.req("/api/leads","POST",c,self.sample())[0],429)
if __name__=="__main__":unittest.main(verbosity=2)
