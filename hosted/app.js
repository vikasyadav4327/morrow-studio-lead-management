"use strict";
const form=document.getElementById("lead-form"), submit=document.getElementById("submit"), error=document.getElementById("form-error"), confirm=document.getElementById("confirmation");
const nav=document.getElementById("nav"),toggle=document.getElementById("nav-toggle");
toggle.addEventListener("click",()=>{const open=toggle.getAttribute("aria-expanded")!=="true";toggle.setAttribute("aria-expanded",String(open));toggle.setAttribute("aria-label",open?"Close navigation":"Open navigation");nav.classList.toggle("open",open);});
nav.addEventListener("click", e=>{if(e.target.closest("a")){nav.classList.remove("open");toggle.setAttribute("aria-expanded","false");toggle.setAttribute("aria-label","Open navigation");}});
document.querySelectorAll("[data-service]").forEach(link=>link.addEventListener("click",()=>{document.getElementById("service").value=link.dataset.service;}));
document.getElementById("name").addEventListener("change",e=>{document.getElementById("email").selectedIndex=e.target.selectedIndex});
let requestKey=crypto.randomUUID(), lastBody=null;
submit.disabled=false;
form.addEventListener("submit",async e=>{
 e.preventDefault();if(!form.reportValidity())return;
 const data=Object.fromEntries(new FormData(form));
 if(!data.email.toLowerCase().endsWith("@example.invalid")){error.textContent="Use a fictional address ending in @example.invalid.";error.hidden=false;document.getElementById("email").focus();return}
 const body=JSON.stringify(data);if(lastBody!==null&&lastBody!==body){requestKey=crypto.randomUUID()}lastBody=body;
 error.hidden=true;submit.disabled=true;submit.textContent="Saving locally…";
 try{
  const res=await fetch("/api/leads",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...data,request_key:requestKey})});
  const result=await res.json();if(!res.ok)throw Error(result.error||"Unable to save this inquiry.");
  form.hidden=true;confirm.hidden=false;document.getElementById("reference").textContent="Reference M-"+String(result.id).padStart(4,"0")+(result.replayed?" · Existing saved inquiry.":" · Saved in your demo session.");confirm.focus();
 }catch(e){error.textContent=e.message||"The demo server is unavailable. Please retry.";error.hidden=false;}
 finally{submit.disabled=false;submit.textContent="Save demo inquiry";const arrow=document.createElement("span");arrow.className="arrow";arrow.setAttribute("aria-hidden","true");submit.append(arrow);}
});
document.getElementById("another").addEventListener("click",()=>{form.reset();requestKey=crypto.randomUUID();lastBody=null;form.hidden=false;confirm.hidden=true;document.getElementById("name").focus();});
