"""Check visible text/background contrast in Chromium via computed styles.

Text rendered over a gradient/image needs manual inspection. All text in the site and workspace sits over solid CSS backgrounds; the hero caption is below the image.
Disabled controls are outside the active control contrast requirement.
"""
AUDIT_JS = r"""
() => {
 const rgb = v => {
   const p = v.match(/rgba?\(([^)]+)\)/);
   if (!p) throw Error('Unsupported color: '+v);
   const a=p[1].split(',').map(Number); if(a.length===3)a.push(1); return a;
 };
 const over=(f,b)=>{const a=f[3]+b[3]*(1-f[3]);return [0,1,2].map(i=>(f[i]*f[3]+b[i]*b[3]*(1-f[3]))/a).concat(a)};
 const lum=(c)=>c.slice(0,3).map(v=>{v=v/255;return v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[0.2126,0.7152,0.0722][i],0);
 const ratio=(a,b)=>(Math.max(lum(a),lum(b))+.05)/(Math.min(lum(a),lum(b))+.05);
 const back=(e)=>{let stack=[];for(let n=e;n;n=n.parentElement)stack.push(rgb(getComputedStyle(n).backgroundColor));return stack.reverse().reduce((b,f)=>over(f,b),[255,255,255,1])};
 const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 for(let n=w.nextNode();n;n=w.nextNode()){
  const el=n.parentElement,t=n.textContent.trim(),s=getComputedStyle(el);
  if(!t||el.closest('script,style,noscript,svg,[hidden],:disabled,dialog:not([open])')||!el.getClientRects().length||s.visibility!=='visible'||s.display==='none')continue;
  const bg=back(el),f=rgb(s.color);
  out.push({label:t.slice(0,72),size:parseFloat(s.fontSize),ratio:ratio(over(f,bg),bg),weight:s.fontWeight});
 }
 for(const el of document.querySelectorAll('input[placeholder],textarea[placeholder]')){
  if(!el.getClientRects().length||el.value||el.disabled)continue;
  const bg=back(el),f=rgb(getComputedStyle(el,'::placeholder').color);
  out.push({label:'placeholder: '+el.placeholder,size:parseFloat(getComputedStyle(el,'::placeholder').fontSize),ratio:ratio(over(f,bg),bg),weight:'400'});
 }
 return out;
}
"""
def audit_text(page):
    rows = page.evaluate(AUDIT_JS)
    assert rows, "No text inspected"
    bad = [r for r in rows if r["ratio"] < (3.0 if r["size"] >= 24 or (r["size"] >= 18.66 and int(r["weight"]) >= 700) else 4.5)]
    return rows, bad
