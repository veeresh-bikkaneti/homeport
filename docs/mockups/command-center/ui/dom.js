// Tiny DOM helpers shared by components.
// Layer: ui. Allowed imports: core, ui.

const $=id=>document.getElementById(id), H=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const actB=(label,cmd,cls="")=>`<button class="act ${cls}" data-cmd="${H(cmd)}">${H(label)}<code>${H(cmd)}</code></button>`;
function miniSpark(a,lo,hi,col){const X=i=>i/(a.length-1)*200,Y=v=>20-(v-lo)/(hi-lo)*18;let d="",pen=false;a.forEach((v,i)=>{if(v==null){pen=false;return}d+=(pen?"L":"M")+X(i).toFixed(1)+" "+Y(v).toFixed(1);pen=true});
  return `<svg viewBox="0 0 200 22" preserveAspectRatio="none" aria-hidden="true"><path d="${d}" fill="none" stroke="${col}" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>`}
export {$,H,actB,miniSpark};
