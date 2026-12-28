"use strict";
const $=id=>document.getElementById(id);
const STATUSES=["New","In review","Consultation planned","Closed"];
const esc=(s)=>String(s??"");
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=esc(text);if(cls)n.className=cls;return n};
let list=[],current=null,trigger=null,loading=false,conflict=false,detailLoading=false,detailToken=0,refreshAgain=false;
const dialog=$("detail");
const idText=id=>"M-"+String(id).padStart(4,"0");
const dateText=s=>s?new Date(s).toISOString().slice(0,10):"—";
const classStatus=s=>({"New":"new","In review":"review","Consultation planned":"planned","Closed":"closed"}[s]||"closed");
async function call(path, data){
 const options=data?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)}:{};
 const res=await fetch(path,options);const payload=await res.json();
 if(!res.ok){let e=Error(payload.error||"Local request failed.");e.status=res.status;throw e}return payload;
}
function metrics(m){
 $("m-total").textContent=m.total;$("m-new").textContent=m.by_status.New;$("m-review").textContent=m.by_status["In review"];$("m-planned").textContent=m.by_status["Consultation planned"];
 const dist=$("distribution"),legend=$("legend");dist.replaceChildren();legend.replaceChildren();
 for(const s of STATUSES){const n=m.by_status[s]||0;if(n){const bar=el("span",undefined,"segment "+classStatus(s));bar.style.setProperty("--fraction",n);bar.setAttribute("aria-label",s+": "+n);dist.append(bar)}
 const item=el("li",undefined);const dot=el("span",undefined,"status-dot "+classStatus(s));item.append(dot,el("span",s),el("b",n));legend.append(item)}
 const mix=$("service-summary");mix.replaceChildren();for(const [s,n] of Object.entries(m.by_service)){const r=el("div",undefined,"mix-row");r.append(el("span",s),el("strong",n));mix.append(r)}
}
function render(){
 const search=$("search").value.trim().toLowerCase(),status=$("status-filter").value;
 let rows=list.filter(r=>(!status||r.status===status)&&(!search||[r.name,r.email,r.service,r.space,idText(r.id)].some(x=>x.toLowerCase().includes(search))));
 $("result-count").textContent=rows.length+" of "+list.length+" inquiries";$("records").replaceChildren();$("empty").hidden=rows.length>0;
 for(const r of rows){
  const tr=el("tr"),person=el("td");person.append(el("strong",r.name),el("small",idText(r.id)+" · "+r.email));
  const service=el("td");service.append(el("strong",r.service),el("small",r.space));
  const stage=el("td");stage.append(el("span",r.status,"stage "+classStatus(r.status)));
  const action=el("td"),button=el("button","Open","mini-button");button.type="button";button.setAttribute("aria-label","Open "+idText(r.id)+" "+r.name);button.addEventListener("click",()=>openDetail(r.id,button));action.append(button);
  tr.append(person,service,el("td",r.budget),stage,el("td",dateText(r.updated_at)),action);$("records").append(tr);
 }
}
async function refresh(){
 if(loading){refreshAgain=true;return}loading=true;$("refresh").disabled=true;$("load-error").hidden=true;
 try{const result=await call("/api/leads");list=result.leads;metrics(result.metrics);render()}
 catch(e){$("load-error").textContent=e.message;$("load-error").hidden=false}
 finally{loading=false;$("refresh").disabled=false;if(refreshAgain){refreshAgain=false;void refresh()}}
}
function renderDetail(data,{keepNote=false}={}){
 const draft=keepNote?$("note").value:"";current=data;conflict=false;$("save").disabled=false;$("reload").disabled=false;$("reload").hidden=true;$("update-error").hidden=true;
 $("detail-ref").textContent=idText(data.id)+" · Revision "+data.revision;$("detail-title").textContent=data.name;$("edit-status").value=data.status;$("note").value=draft;
 const info=$("detail-info");info.replaceChildren();const dl=el("dl",undefined,"detail-grid");for(const [label,value] of [["Email",data.email],["Service",data.service],["Space",data.space],["Budget",data.budget],["Brief",data.brief||"Not specified"]]){const row=el("div");row.append(el("dt",label),el("dd",value));dl.append(row)}info.append(dl);
 const history=$("events");history.replaceChildren();for(const event of data.events){const item=el("li");item.append(el("b",event.kind),el("small",event.at),el("p",event.note||"Status updated."));history.append(item)}
}
async function openDetail(id,button){
 if(detailLoading)return;detailLoading=true;const token=++detailToken;
 trigger=button;$("update-message").textContent="";
 try{const data=await call("/api/leads/"+id);if(token!==detailToken)return;renderDetail(data);dialog.showModal();$("close").focus()}
 catch(e){$("load-error").textContent=e.message;$("load-error").hidden=false}
 finally{detailLoading=false}
}
$("close").addEventListener("click",()=>dialog.close());
dialog.addEventListener("close",()=>{detailToken++;if(trigger?.isConnected)trigger.focus();else $("refresh").focus()});
const sameDetail=(token,id)=>dialog.open&&detailToken===token&&current?.id===id;
$("update-form").addEventListener("submit",async e=>{
 e.preventDefault();if(!current||conflict||$("save").disabled)return;
 const token=detailToken,id=current.id,payload={revision:current.revision,status:$("edit-status").value,note:$("note").value};
 $("save").disabled=true;$("update-error").hidden=true;$("update-message").textContent="";
 try{
  const result=await call("/api/leads/"+id,payload);
  if(sameDetail(token,id)){renderDetail(result);$("update-message").textContent="Update saved in your demo session."}
  await refresh()
 }catch(e){
  if(!sameDetail(token,id))return;
  $("update-error").textContent=e.message;$("update-error").hidden=false;
  if(e.status===409){conflict=true;$("reload").hidden=false;$("reload").focus()}
 }finally{if(sameDetail(token,id))$("save").disabled=conflict}
});
$("reload").addEventListener("click",async()=>{
 if(!current||$("reload").disabled)return;
 const token=detailToken,id=current.id;$("reload").disabled=true;
 try{
  const data=await call("/api/leads/"+id);
  if(!sameDetail(token,id))return;
  renderDetail(data,{keepNote:true});$("update-message").textContent="Record reloaded. Review the current stage and your retained note before saving.";
  await refresh();if(sameDetail(token,id))$("edit-status").focus()
 }catch(e){if(sameDetail(token,id)){$("update-error").textContent=e.message;$("update-error").hidden=false}}
 finally{if(sameDetail(token,id))$("reload").disabled=false}
});
$("refresh").addEventListener("click",refresh);$("search").addEventListener("input",render);$("status-filter").addEventListener("change",render);refresh();
