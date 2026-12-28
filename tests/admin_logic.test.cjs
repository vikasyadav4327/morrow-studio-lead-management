"use strict";
// Independent lightweight logic tests against actual admin.js with controlled DOM/network doubles.
// Node only: this is NOT a substitute for real-browser layout or accessibility testing.
const test=require("node:test"), assert=require("node:assert/strict"), fs=require("node:fs"), path=require("node:path"), vm=require("node:vm");
const source=fs.readFileSync(path.join(__dirname,"..","admin.js"),"utf8");
class Element{
 constructor(tag="div"){this.tagName=tag;this.children=[];this.value="";this._text="";this.hidden=false;this.disabled=false;this.open=false;this.isConnected=true;this.listeners={};this.style={setProperty(){}};this.attrs={}}
 append(...nodes){this.children.push(...nodes)}
 replaceChildren(...nodes){this.children=[...nodes];this._text=""}
 set textContent(v){this._text=String(v);this.children=[]}
 get textContent(){return this._text+this.children.map(n=>n?.textContent??String(n)).join("")}
 set innerHTML(_){throw Error("Unexpected HTML injection in test DOM")}
 setAttribute(k,v){this.attrs[k]=String(v)}
 addEventListener(k,fn){(this.listeners[k]??=[]).push(fn)}
 async emit(k,event={preventDefault(){}}){for(const fn of this.listeners[k]??[])await fn(event)}
 showModal(){this.open=true}
 close(){this.open=false;void this.emit("close")}
 focus(){}
}
const response=(data,status=200)=>({ok:status<400,status,json:async()=>structuredClone(data)});
const tick=()=>new Promise(r=>setImmediate(r));
function makeRecord(id,name,status,service,space,brief="Fictional example"){
 return {id,name,email:"demo"+id+"@example.invalid",service,space,budget:"Not decided",brief,status,revision:1,
 created_at:"2026-05-08T09:15:00+00:00",updated_at:"2026-05-08T09:15:00+00:00",events:[]};
}
async function harness(){
 const records=[makeRecord(1,"Alex Example","New","Garden design","Garden / yard","<b>literal</b><script>not executable</script>"),
 makeRecord(2,"Riley Example","In review","Planting design","Courtyard / patio"),
 makeRecord(3,"Avery Example","Closed","Seasonal care","Garden / yard")];
 const map=new Map(),byId=(id)=>{if(!map.has(id))map.set(id,new Element());return map.get(id)};
 const h={records,byId,postHandler:null,getHandler:null,listHandler:null,listCount:0};
 const metrics=()=>({total:records.length,by_status:Object.fromEntries(["New","In review","Consultation planned","Closed"].map(s=>[s,records.filter(x=>x.status===s).length])),by_service:Object.fromEntries(["Garden design","Planting design","Seasonal care"].map(s=>[s,records.filter(x=>x.service===s).length]))});
 async function fetch(url,opts){
  if(url==="/api/leads"){h.listCount++;if(h.listHandler)return h.listHandler();return response({leads:records,metrics:metrics()})}
  const id=Number(url.split("/").pop()),record=records.find(x=>x.id===id);
  if(opts?.method==="POST"){assert.ok(h.postHandler,"Missing POST test handler");return h.postHandler(id,JSON.parse(opts.body))}
  if(h.getHandler)return h.getHandler(id,record);
  return response(record);
 }
 const ctx=vm.createContext({document:{getElementById:byId,createElement:tag=>new Element(tag)},fetch,console});
 vm.runInContext(source,ctx);
 await tick();h.ctx=ctx;h.open=async id=>{await ctx.openDetail(id,new Element("button"));assert.ok(byId("detail").open)};
 return h;
}
function defer(){let resolve;const promise=new Promise(r=>{resolve=r});return {promise,resolve}}
test("search by name, email, ID, space and combined stage filters use actual admin code",async()=>{
 const h=await harness(),$=h.byId;
 assert.equal($("records").children.length,3);
 for(const q of ["alex","demo1@example.invalid","M-0001"]){$("search").value=q;await $("search").emit("input");assert.equal($("records").children.length,1);assert.match($("records").textContent,/Alex Example/)}
 $("search").value="Garden / yard";await $("search").emit("input");assert.equal($("records").children.length,2);
 $("status-filter").value="Closed";await $("status-filter").emit("change");assert.equal($("records").children.length,1);assert.match($("records").textContent,/Avery Example/);
 $("status-filter").value="In review";await $("status-filter").emit("change");assert.equal($("records").children.length,0);assert.equal($("empty").hidden,false);
 assert.equal($("result-count").textContent,"0 of 3 inquiries");
});
test("HTML-like brief remains literal and no innerHTML setter used",async()=>{
 const h=await harness();await h.open(1);
 assert.match(h.byId("detail-info").textContent,/<b>literal<\/b><script>not executable<\/script>/);
 assert.equal(h.byId("detail-title").textContent,"Alex Example");
});
test("stale 409 keeps draft, disables save until explicit reload",async()=>{
 const h=await harness(),$=h.byId;await h.open(1);
 $("note").value="Keep this draft";$("edit-status").value="Closed";
 h.postHandler=()=>response({error:"This inquiry changed in another tab. Reload before saving."},409);
 await $("update-form").emit("submit");
 assert.equal($("save").disabled,true);assert.equal($("reload").hidden,false);assert.equal($("note").value,"Keep this draft");
 h.records[0].revision=2;h.records[0].status="In review";
 await $("reload").emit("click");
 assert.equal($("save").disabled,false);assert.equal($("reload").hidden,true);assert.equal($("note").value,"Keep this draft");assert.equal($("edit-status").value,"In review");assert.match($("detail-ref").textContent,/Revision 2/);
});
test("late save response cannot replace a different open inquiry",async()=>{
 const h=await harness(),$=h.byId;await h.open(1);const pending=defer();
 h.postHandler=(id,payload)=>{assert.equal(id,1);assert.equal(payload.revision,1);return pending.promise};
 $("edit-status").value="In review";$("note").value="First record note";
 const oldSave=$("update-form").emit("submit");await tick();
 $("detail").close();await h.open(2);$("note").value="Second record draft";
 h.records[0].status="In review";h.records[0].revision=2;
 pending.resolve(response(h.records[0]));await oldSave;
 assert.equal($("detail-title").textContent,"Riley Example");assert.equal($("note").value,"Second record draft");assert.match($("detail-ref").textContent,/M-0002/);
});
test("late reload response cannot replace a different open inquiry",async()=>{
 const h=await harness(),$=h.byId;await h.open(1);
 h.postHandler=()=>response({error:"stale"},409);$("note").value="first";await $("update-form").emit("submit");
 const pending=defer();h.getHandler=(id,record)=>id===1?pending.promise:response(record);
 const oldReload=$("reload").emit("click");await tick();
 $("detail").close();await h.open(2);$("note").value="second";
 h.records[0].revision=2;pending.resolve(response(h.records[0]));await oldReload;
 assert.equal($("detail-title").textContent,"Riley Example");assert.equal($("note").value,"second");assert.match($("detail-ref").textContent,/M-0002/);
});
test("refresh asked during active fetch queues a follow-up rather than silently dropping it",async()=>{
 const h=await harness();const pending=defer();const previous=h.listCount;
 let first=true;
 h.listHandler=()=>{if(first){first=false;return pending.promise}return response({leads:h.records,metrics:{total:h.records.length,by_status:{"New":1,"In review":1,"Consultation planned":0,"Closed":1},by_service:{"Garden design":1,"Planting design":1,"Seasonal care":1}}})};
 const active=h.ctx.refresh();await tick();await h.ctx.refresh();
 pending.resolve(response({leads:h.records,metrics:{total:h.records.length,by_status:{"New":1,"In review":1,"Consultation planned":0,"Closed":1},by_service:{"Garden design":1,"Planting design":1,"Seasonal care":1}}}));
 await active;await tick();assert.equal(h.listCount,previous+2);
});
