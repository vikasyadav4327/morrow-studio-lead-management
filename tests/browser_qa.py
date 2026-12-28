"""Real Chromium end-to-end workflow and screenshot generator."""
import os,sys,tempfile,threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from contrast_audit import audit_text
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app import Store, ThreadingHTTPServer, handler
SHOTS=ROOT/"screenshots";SHOTS.mkdir(exist_ok=True)
def check(page, name, number):
    rows,bad=audit_text(page)
    assert not bad,(name,bad)
    small=[r["ratio"] for r in rows if r["size"]<24 and not(r["size"]>=18.66 and int(r["weight"])>=700)]
    print(f"PASS {int(number):02d} {name} ({len(rows)} audited runs; minimum normal text {min(small):.2f}:1)")
def overflow(page):
    expected=page.viewport_size["width"]
    dims=page.evaluate("()=>({inner:innerWidth,client:document.documentElement.clientWidth,doc:document.documentElement.scrollWidth,body:document.body.scrollWidth})")
    return dims["inner"]==expected and (expected>760 or dims["client"]==expected) and dims["client"]<=expected and dims["doc"]<=dims["client"] and dims["body"]<=dims["client"]
def fill(page,name):
    page.locator("#name").fill(name)
    page.locator("#email").fill("demo@example.invalid")
    page.locator("#space").select_option("Courtyard / patio")
    page.locator("#budget").select_option("£2,000–£5,000")
    page.locator("#brief").fill("A quiet courtyard with shade, planters and a small seating area.")
def wait_total(page,n):expect(page.locator("#m-total")).to_have_text(str(n))
with tempfile.TemporaryDirectory() as tmp:
 store=Store(Path(tmp)/"test.sqlite3")
 srv=ThreadingHTTPServer(("127.0.0.1",0),handler(store));t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
 url=f"http://127.0.0.1:{srv.server_port}"
 try:
  with sync_playwright() as p:
   launch={"headless":True,"args":["--no-sandbox","--disable-dev-shm-usage","--disable-gpu"]}
   if os.getenv("CHROMIUM_PATH"):launch["executable_path"]=os.environ["CHROMIUM_PATH"]
   b=p.chromium.launch(**launch)
   requests=[];errors=[]
   def page(**kwargs):
    q=b.new_page(reduced_motion="reduce",**kwargs)
    q.on("request",lambda r:requests.append((r.method,r.url)))
    q.on("pageerror",lambda e:errors.append(str(e)))
    q.on("console",lambda e: errors.append("Console: "+e.text) if e.type=="error" and not any(x in e.text for x in ["409 (Conflict)","400 (Bad Request)"]) else None)
    return q
   q=page(viewport={"width":1440,"height":1040},device_scale_factor=1)
   q.goto(url);assert overflow(q)
   assert q.locator("img").evaluate_all("(els)=>els.every(x=>x.complete&&x.naturalWidth>0)")
   assert q.locator("figcaption").nth(0).inner_text().find("Not a completed project")>=0
   print("PASS 01 editorial homepage, local imagery, explicit provenance and desktop no overflow")
   q.screenshot(path=str(SHOTS/"01-studio-desktop.png"))
   q.screenshot(path=str(SHOTS/"02-studio-full.png"),full_page=True)
   check(q,"desktop text contrast",2)
   q.keyboard.press("Tab");assert q.locator(".skip").evaluate("(e)=>document.activeElement===e")
   q.keyboard.press("Enter");assert q.evaluate("location.hash")=="#main"
   print("PASS 03 keyboard skip navigation")
   q.get_by_text("Read the concept plan").click();assert q.locator(".plan-note").evaluate("e=>e.open")
   for name,service in [("Discuss garden design","Garden design"),("Discuss planting design","Planting design"),("Discuss seasonal care","Seasonal care")]:
    q.get_by_role("link",name=name).click();assert q.locator("#service").input_value()==service
   print("PASS 04 concept disclosure and all service CTAs preselect local form")
   q.locator("#submit").click();assert not q.locator("#name").evaluate("e=>e.validity.valid")
   q.locator("#name").fill("Fictional Browser Example");q.locator("#email").fill("sample@example.com")
   q.locator("#submit").click();assert not q.locator("#email").evaluate("e=>e.validity.valid")
   print("PASS 05 browser required and fictional email validation")
   fill(q,"Fictional Browser Example")
   q.locator("#inquiry").screenshot(path=str(SHOTS/"06-project-inquiry.png"))
   q.locator("#submit").click();q.locator("#confirmation").wait_for()
   assert "M-0007" in q.locator("#reference").inner_text() and q.locator("#confirmation").evaluate("e=>document.activeElement===e")
   assert store.detail(7)["brief"]=="A quiet courtyard with shade, planters and a small seating area."
   assert q.evaluate("localStorage.length===0&&sessionStorage.length===0")
   print("PASS 06 intake creates and confirms one durable local record; no browser storage")
   q.locator("#inquiry").screenshot(path=str(SHOTS/"07-confirmation.png"))
   q.get_by_role("link",name="View studio workspace").click();wait_total(q,7)
   assert q.locator("#m-new").inner_text()=="3"
   assert q.locator("#records tr").count()==7 and "Fictional Browser Example" in q.locator("#records").inner_text()
   print("PASS 07 workspace metrics update and new lead visible")
   q.screenshot(path=str(SHOTS/"04-inquiry-workspace.png"),full_page=True)
   check(q,"workspace text contrast",8)
   q.locator("#search").fill("Fictional Browser");assert q.locator("#records tr").count()==1
   q.locator("#status-filter").select_option("Closed");assert q.locator("#empty").is_visible()
   q.locator("#status-filter").select_option("New");assert q.locator("#records tr").count()==1
   print("PASS 09 combined filters and empty result state")
   q.get_by_role("button",name="Open M-0007 Fictional Browser Example").click();q.locator("#detail").wait_for()
   assert q.locator("#detail-info").inner_text().find("A quiet courtyard")>=0 and q.locator("#detail-info b").count()==0
   assert q.locator("#close").evaluate("e=>document.activeElement===e")
   check(q,"dialog text contrast",10)
   q.locator("#edit-status").select_option("In review");q.locator("#note").fill("Clarify scope for fictional terrace")
   q.locator("#save").click();expect(q.locator("#update-message")).to_have_text("Update saved locally.")
   assert store.detail(7)["revision"]==2 and store.detail(7)["status"]=="In review"
   q.locator("#detail").screenshot(path=str(SHOTS/"08-inquiry-detail.png"))
   q.keyboard.press("Escape");assert not q.locator("#detail").is_visible()
   print("PASS 11 actual status/note update and keyboard modal close")
   q.reload();wait_total(q,7);assert q.locator("#m-review").inner_text()=="3"
   print("PASS 12 reload retains records and status")
   q2=page(viewport={"width":1200,"height":880});q2.goto(url+"/admin");wait_total(q2,7)
   q.get_by_role("button",name="Open M-0007 Fictional Browser Example").click();q.locator("#detail").wait_for()
   q2.get_by_role("button",name="Open M-0007 Fictional Browser Example").click();q2.locator("#detail").wait_for()
   q.locator("#edit-status").select_option("Consultation planned");q.locator("#note").fill("Demo consultation planning");q.locator("#save").click();expect(q.locator("#update-message")).to_have_text("Update saved locally.")
   q2.locator("#edit-status").select_option("Closed");q2.locator("#note").fill("Retain stale draft note")
   q2.locator("#save").click();q2.locator("#reload").wait_for()
   assert q2.locator("#save").is_disabled() and q2.locator("#note").input_value()=="Retain stale draft note"
   assert store.detail(7)["status"]=="Consultation planned"
   q2.locator("#reload").click();expect(q2.locator("#update-message")).to_contain_text("Record reloaded")
   assert q2.locator("#edit-status").input_value()=="Consultation planned" and q2.locator("#note").input_value()=="Retain stale draft note"
   print("PASS 13 stale two-tab 409, draft retained, explicit reload; no overwrite")
   q2.keyboard.press("Escape");q.keyboard.press("Escape")
   m=page(viewport={"width":390,"height":844},device_scale_factor=1,is_mobile=True,has_touch=True);m.goto(url);assert overflow(m)
   m.screenshot(path=str(SHOTS/"03-studio-mobile.png"))
   m.get_by_role("button",name="Open navigation").click();assert m.locator("#nav").is_visible()
   check(m,"mobile open-menu text contrast",14)
   m.get_by_role("link",name="Start a project").click();assert not m.locator("#nav").is_visible()
   m.get_by_role("link",name="Discuss garden design").click();fill(m,"Mobile Browser Example")
   m.locator("#submit").click();m.locator("#confirmation").wait_for();assert "M-0008" in m.locator("#reference").inner_text()
   print("PASS 15 responsive navigation, form preselection and actual mobile intake")
   m.get_by_role("link",name="View studio workspace").click();wait_total(m,8);assert overflow(m)
   assert m.locator(".table-scroll").evaluate("e=>e.scrollWidth>e.clientWidth")
   m.locator(".table-scroll").evaluate("e=>e.scrollLeft=e.scrollWidth");assert m.locator(".table-scroll").evaluate("e=>e.scrollLeft>0")
   m.locator(".table-scroll").evaluate("e=>e.scrollLeft=0")
   m.screenshot(path=str(SHOTS/"05-workspace-mobile.png"),full_page=True)
   print("PASS 16 mobile workspace bounded table scrolling")
   narrow=page(viewport={"width":320,"height":700},is_mobile=True,has_touch=True);narrow.goto(url);assert overflow(narrow);narrow.goto(url+"/admin");wait_total(narrow,8);assert overflow(narrow)
   print("PASS 17 320px site/workspace no document overflow")
   nojs=page(java_script_enabled=False);nojs.goto(url);assert nojs.locator("#submit").is_disabled()
   print("PASS 18 no-JS form remains disabled")
   # Verify hostile HTML-like brief is rendered only as text in a separate synthetic record.
   from uuid import uuid4
   malicious={"name":"Escaping Example","email":"escape@example.invalid","service":"Garden design","space":"Garden / yard","budget":"Not decided","brief":"<b>literal sample</b><script>bad()</script>","request_key":str(uuid4())}
   result=q.request.post(url+"/api/leads",data=malicious)
   assert result.status==201
   q.goto(url+"/admin");wait_total(q,9)
   q.get_by_role("button",name="Open M-0009 Escaping Example").click();q.locator("#detail").wait_for()
   assert "<b>literal sample</b><script>bad()</script>" in q.locator("#detail-info").inner_text()
   assert q.locator("#detail-info b,#detail-info script").count()==0
   print("PASS 20 HTML-shaped input rendered as literal text in detail")
   assert all(u.startswith(url) for _,u in requests),requests
   assert not errors,errors
   print("PASS 19 no external requests or unexpected JavaScript errors")
   b.close()
 finally:srv.shutdown();srv.server_close();t.join()


