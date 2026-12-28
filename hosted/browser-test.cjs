"use strict";
// Real isolated headless Chromium regression. Uses Node >= 22 built-in WebSocket (no browser package).
// Only the test's own temporary profile and SQLite database; never the user's live Chrome profile.
const assert=require("node:assert/strict"), fs=require("node:fs"), os=require("node:os"), path=require("node:path"), {spawn}=require("node:child_process");
const ROOT=path.resolve(__dirname,".."), TMP=fs.mkdtempSync(path.join(os.tmpdir(),"morrow-headless-"));
const PYTHON=process.env.PYTHON||"python", CHROME=process.env.CHROMIUM_PATH;
if(!CHROME)throw Error("Set CHROMIUM_PATH to an installed Chromium/Chrome executable.");
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn,msg,timeout=15000){const end=Date.now()+timeout;let last;while(Date.now()<end){try{const v=await fn();if(v)return v}catch(e){last=e}await wait(120)}throw Error(msg+(last?": "+last.message:""))}
let server,chrome,socket;const pending=new Map();let id=0;
const errors=[],requests=[];
function cdp(method,params={}){
 const mid=++id;return new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>{pending.delete(mid);reject(Error("CDP timeout: "+method))},12000);
  pending.set(mid,{resolve,reject,timer});socket.send(JSON.stringify({id:mid,method,params}));
 });
}
async function run(){
 let log="";
 server=spawn(PYTHON,[path.join(ROOT,"hosted","server.py"),"--local-test","--port","0"],{cwd:ROOT,windowsHide:true,env:{...process.env,PYTHONDONTWRITEBYTECODE:"1"},stdio:["ignore","pipe","ignore"]});
 server.stdout.on("data",x=>log+=x.toString());
 const url=await until(()=>log.match(/http:\/\/127\.0\.0\.1:\d+\//)?.[0],"test server failed to start");
 const base=url.slice(0,-1);
 const profile=path.join(TMP,"profile");
 chrome=spawn(CHROME,["--headless=new","--disable-gpu","--disable-background-networking","--disable-extensions","--disable-sync","--disable-component-update","--no-first-run","--no-default-browser-check","--renderer-process-limit=1","--remote-debugging-address=127.0.0.1","--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"],
 {windowsHide:true,stdio:["ignore","ignore","ignore"]});
 const portfile=path.join(profile,"DevToolsActivePort");
 const port=await until(()=>fs.existsSync(portfile)&&Number(fs.readFileSync(portfile,"utf8").split(/\r?\n/)[0]),"headless browser startup");
 const page=await until(async()=>{const x=await fetch("http://127.0.0.1:"+port+"/json/list",{signal:AbortSignal.timeout(1800)});return (await x.json()).find(i=>i.type==="page")},"headless page target");
 socket=new WebSocket(page.webSocketDebuggerUrl);await new Promise((resolve,reject)=>{socket.addEventListener("open",resolve,{once:true});socket.addEventListener("error",reject,{once:true})});
 socket.addEventListener("message",event=>{
  const m=JSON.parse(String(event.data));
  if(m.id&&pending.has(m.id)){const {resolve,reject,timer}=pending.get(m.id);clearTimeout(timer);pending.delete(m.id);m.error?reject(Error(JSON.stringify(m.error))):resolve(m.result)}
  if(m.method==="Runtime.exceptionThrown")errors.push(m.params.exceptionDetails.text);
  if(m.method==="Network.requestWillBeSent")requests.push(m.params.request.url);
 });
 await cdp("Page.enable");await cdp("Runtime.enable");await cdp("Network.enable");
 async function evaluate(expression){
  const x=await cdp("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});
  if(x.exceptionDetails)throw Error(x.exceptionDetails.text);return x.result.value;
 }
 async function metrics(w,h,mobile){
  await cdp("Emulation.setDeviceMetricsOverride",{width:w,height:h,deviceScaleFactor:1,mobile,screenWidth:w,screenHeight:h});
  await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile});
  await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
 }
 async function go(s,ready){
  await cdp("Page.navigate",{url:base+s});
  await until(()=>evaluate("location.pathname==="+JSON.stringify(s)+"&&document.readyState==='complete'&&("+ready+")"),"navigation "+s);
 }
 async function dimensions(w,table){
  const d=await evaluate("(()=>({inner:innerWidth,client:document.documentElement.clientWidth,doc:document.documentElement.scrollWidth,body:document.body.scrollWidth,tableClient:document.querySelector('.table-scroll')?.clientWidth,tableScroll:document.querySelector('.table-scroll')?.scrollWidth}))()");
  assert.equal(d.inner,w,JSON.stringify(d));if(w<=760)assert.equal(d.client,w,JSON.stringify(d));assert.ok(d.client<=w&&d.doc<=d.client&&d.body<=d.client,JSON.stringify(d));
  if(table)assert.ok(d.tableScroll>d.tableClient,JSON.stringify(d));
  return d;
 }
 async function shot(name,w){
  const h=await evaluate("Math.ceil(Math.max(document.documentElement.scrollHeight,document.body.scrollHeight))");
  const x=await cdp("Page.captureScreenshot",{format:"png",captureBeyondViewport:true,clip:{x:0,y:0,width:w,height:h,scale:1}});
  fs.writeFileSync(path.join(ROOT,"screenshots",name),Buffer.from(x.data,"base64"));console.log("Actual browser screenshot:",name,w+"x"+h);
 }
 await metrics(390,844,true);await go("/",'!document.querySelector("#submit").disabled');console.log("PASS homepage viewport 390",await dimensions(390,false));
 await evaluate("document.querySelector('[data-service]').click();document.querySelector('#name').value='Taylor Example';document.querySelector('#email').value='taylor@example.invalid';document.querySelector('#space').value='Courtyard / patio';document.querySelector('#budget').selectedIndex=2;document.querySelector('#brief').value='Layered planting and a quiet seating area.';document.querySelector('#lead-form').requestSubmit()");
 await until(()=>evaluate("!document.querySelector('#confirmation').hidden&&document.querySelector('#reference').textContent.includes('M-0007')"),"browser inquiry confirmation");console.log("PASS actual browser inquiry created");
 await go("/admin","document.querySelector('#m-total').textContent==='7'");
 console.log("PASS workspace viewport 390",await dimensions(390,true));
 await evaluate("(()=>{const t=document.querySelector('.table-scroll');t.scrollLeft=t.scrollWidth;return t.scrollLeft})()").then(x=>assert.ok(x>0));
 await evaluate("(()=>{const t=document.querySelector('.table-scroll');t.scrollLeft=0;return t.scrollLeft})()");
 await evaluate("(()=>{const e=document.querySelector('#search');e.value='M-0007';e.dispatchEvent(new Event('input',{bubbles:true}));const s=document.querySelector('#status-filter');s.value='Closed';s.dispatchEvent(new Event('change',{bubbles:true}));})()");
 assert.equal(await evaluate("document.querySelectorAll('#records tr').length"),0);
 await evaluate("(()=>{const s=document.querySelector('#status-filter');s.value='New';s.dispatchEvent(new Event('change',{bubbles:true}));})()");
 assert.equal(await evaluate("document.querySelectorAll('#records tr').length"),1);
 await evaluate("document.querySelector('#records button').click()");
 await until(()=>evaluate("document.querySelector('#detail').open&&document.querySelector('#detail-title').textContent==='Taylor Example'"),"open detail");
 await evaluate("document.querySelector('#edit-status').value='In review';document.querySelector('#note').value='Clarify scope and budget.';document.querySelector('#update-form').requestSubmit()");
 await until(()=>evaluate("document.querySelector('#update-message').textContent==='Update saved in your demo session.'"),"save actual stage update");
 await evaluate("document.querySelector('#close').click();const e=document.querySelector('#search');e.value='';e.dispatchEvent(new Event('input',{bubbles:true}));const s=document.querySelector('#status-filter');s.value='';s.dispatchEvent(new Event('change',{bubbles:true}));");
 await go("/admin","document.querySelector('#m-review').textContent==='3'&&document.querySelector('#m-total').textContent==='7'");
 const saved=await evaluate("fetch('/api/leads/7').then(r=>r.json())");assert.equal(saved.status,"In review");assert.equal(saved.revision,2);assert.equal(saved.events[0].note,"Clarify scope and budget.");console.log("PASS actual search/status filtering, status+note save and reload persistence");
 
 await metrics(320,700,true);await go("/admin","document.querySelector('#m-total').textContent==='7'");
 console.log("PASS workspace viewport 320",await dimensions(320,true));
 await go("/",'!document.querySelector("#submit").disabled');console.log("PASS homepage viewport 320",await dimensions(320,false));
 await metrics(1440,1040,false);await go("/admin","document.querySelector('#m-total').textContent==='7'");console.log("PASS workspace desktop",await dimensions(1440,false));await go("/",'!document.querySelector("#submit").disabled');console.log("PASS homepage desktop",await dimensions(1440,false));
 assert.deepEqual(errors,[]);
 const external=requests.filter(x=>!x.startsWith(base)&&!x.startsWith("data:"));assert.deepEqual(external,[]);
 console.log("PASS no page JavaScript exceptions or external page requests");
}
(async()=>{try{await run()}catch(error){console.error(error);process.exitCode=1}finally{
 if(socket?.readyState===WebSocket.OPEN){try{socket.send(JSON.stringify({id:++id,method:"Browser.close",params:{}}));socket.close()}catch{}}
 for(const p of [chrome,server])if(p&&p.exitCode===null)p.kill();
 await wait(800);
 const root=path.resolve(os.tmpdir()),target=path.resolve(TMP);
 // Verify temporary cleanup target before recursive removal on Windows.
 if(target.startsWith(root+path.sep)&&path.basename(target).startsWith("morrow-headless-"))try{fs.rmSync(target,{recursive:true,force:true,maxRetries:2,retryDelay:200})}catch(e){console.warn("Temporary test cleanup deferred:",e.code)}
}})();

