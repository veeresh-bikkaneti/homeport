// Session timeline with scrubbing and request selection.
// Layer: components. Allowed imports: core, ui (never another component).
import {render} from "../core/bus.js";
import {LANES,N,REQS,S,TLEV,clamp,fmt,now,ser} from "../core/data.js";
import {$,H} from "../ui/dom.js";

export const template=`
    <div class="pnl">
      <div class="ph"><span class="lbl">Session timeline · last 30 min</span>
        <span class="legend"><span><i style="background:var(--blue)"></i>reading prompt</span><span><i style="background:var(--teal)"></i>writing answer</span><span><i style="background:var(--amber)"></i>cut off</span></span></div>
      <div class="tlread" id="tlread">Hover to scrub. Click a bar to open that request.</div>
      <div class="tlbox"><svg id="tl" viewBox="0 0 900 318" role="img" aria-label="Timeline of requests per agent, with speed, GPU load, VRAM and context over the last 30 minutes"></svg></div>
    </div>`;
const X0=118,X1=890,xm=ago=>X0+(30-ago)/30*(X1-X0);
const ROWS=(()=>{let y=8;const r={};LANES.forEach(l=>{r[l]=y;y+=24});r.model=y;y+=30;
  [["speed","speed t/s (last)",10,25],["gpu","GPU load %",0,100],["vram","VRAM GB",0,16],["ctx","context %",0,100]].forEach(([k,lab,lo,hi])=>{r[k]={y,lab,lo,hi};y+=46});r.axis=y+6;return r})();
function drawTL(){const svg=$("tl");let s="";
  for(let m=0;m<=30;m+=5){const x=xm(30-m);s+=`<line x1="${x}" x2="${x}" y1="4" y2="${ROWS.axis-10}" stroke="var(--grid)"/>`}
  LANES.forEach(l=>{const y=ROWS[l];s+=`<text x="4" y="${y+13}">${l}</text><rect class="lane" x="${X0}" y="${y}" width="${X1-X0}" height="18" rx="2"/>`});
  s+=`<text x="4" y="${ROWS.model+13}">model</text><line x1="${X0}" x2="${X1}" y1="${ROWS.model+9}" y2="${ROWS.model+9}" stroke="var(--line)"/>`;
  TLEV.forEach(e=>{const x=xm(e.ago);s+=`<g><title>${H(e.txt)}</title><path d="M${x} ${ROWS.model+2}l6 7-6 7-6-7z" fill="${e.k==="load"?"var(--violet)":"var(--blue)"}"/></g>`});
  s+=`<text x="${xm(29.6)+10}" y="${ROWS.model+13}" fill="var(--violet)">${H(S.model)} loaded</text><text x="${xm(19.2)+10}" y="${ROWS.model+13}" fill="var(--blue)">wizard → Claude Code</text>`;
  REQS.forEach((r,i)=>{const y=ROWS[r.agent];if(y==null)return;const x=xm(r.ago),live=r.st==="Live",w=Math.max(3,(live?r.ago:r.dur/60)/30*(X1-X0)),rw=live?Math.min(w,r.read/60/30*(X1-X0)):Math.max(1.2,w*(r.read/r.dur));
    s+=`<g class="bar${S.req===i?" sel":""}" data-r="${i}" tabindex="0" role="button" aria-label="${H(r.agent)} request, ${fmt(r.prompt)} prompt tokens, ${r.st}">`+
      `<rect x="${x}" y="${y+2}" width="${w}" height="14" rx="2" fill="${r.st==="Cut"?"var(--amber)":"var(--teal)"}" ${live?'opacity=".75"':""}/><rect x="${x}" y="${y+2}" width="${rw}" height="14" rx="2" fill="var(--blue)"/></g>`});
  Object.keys(ROWS).forEach(k=>{const R=ROWS[k];if(!R||!R.lab)return;const a=ser[k],Y=v=>R.y+36-(v-R.lo)/(R.hi-R.lo)*34,X=i=>X0+i/(N-1)*(X1-X0);
    s+=`<text x="4" y="${R.y+16}">${R.lab}</text><text x="4" y="${R.y+30}" fill="var(--ink)">${k==="speed"?(S.mode==="GEN"?now.speed:"-"):now[k]}</text><rect class="lane" x="${X0}" y="${R.y}" width="${X1-X0}" height="38" rx="2" opacity=".55"/>`;
    if(k==="ctx")s+=`<line x1="${X0}" x2="${X1}" y1="${Y(85)}" y2="${Y(85)}" stroke="var(--red)" stroke-dasharray="3 3" opacity=".7"/><text x="${X1-4}" y="${Y(85)-3}" text-anchor="end" fill="var(--red)">85% warn</text>`;
    let d="",pen=false;a.forEach((v,i)=>{if(v==null){pen=false;return}d+=(pen?"L":"M")+X(i).toFixed(1)+" "+Y(v).toFixed(1);pen=true});
    const col={speed:"var(--teal)",gpu:"var(--blue)",vram:"var(--violet)",ctx:"var(--amber)"}[k];
    s+=`<path d="${d}" fill="none" stroke="${col}" stroke-width="1.6" stroke-linejoin="round"/>`});
  [30,20,10,0].forEach(m=>{const x=xm(m);s+=`<text x="${x}" y="${ROWS.axis+8}" text-anchor="${m===0?"end":m===30?"start":"middle"}">${m?"-"+m+" min":"now"}</text>`});
  s+=`<line id="scrub" x1="0" x2="0" y1="4" y2="${ROWS.axis-10}" stroke="var(--ink)" stroke-dasharray="2 3" opacity="0"/>`;
  svg.innerHTML=s}
function tlPointer(e){const svg=$("tl"),r=svg.getBoundingClientRect(),x=(e.clientX-r.left)/r.width*900;if(x<X0||x>X1){tlLeave();return}
  const ago=30-(x-X0)/(X1-X0)*30,i=clamp(Math.round((30-ago)/0.5),0,N-1),t=new Date(Date.now()-ago*60000).toTimeString().slice(0,5),sc=svg.querySelector("#scrub");
  sc.setAttribute("x1",x);sc.setAttribute("x2",x);sc.setAttribute("opacity",".8");
  const rq=REQS.find(q=>ago<=q.ago&&ago>=q.ago-q.dur/60);
  $("tlread").innerHTML=`<b>${t}</b> · ${ser.speed[i]==null?"idle":"<b>"+ser.speed[i]+"</b> t/s"} · GPU <b>${ser.gpu[i]}%</b> · VRAM <b>${ser.vram[i]}</b> GB · context <b>${ser.ctx[i]}%</b>${rq?" · "+H(rq.agent):""}`}
function tlLeave(){const sc=$("tl").querySelector("#scrub");if(sc)sc.setAttribute("opacity","0");$("tlread").textContent="Hover to scrub. Click a bar to open that request."}
const openReq=g=>{if(!g)return;S.req=+g.dataset.r;render()};

/* inspector */
// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
  $("tl").addEventListener("pointermove",tlPointer);$("tl").addEventListener("pointerleave",tlLeave);
  $("tl").addEventListener("click",e=>openReq(e.target.closest(".bar")));
  $("tl").addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){const g=e.target.closest(".bar");if(g){e.preventDefault();openReq(g);$("insp").focus?.()}}});}
// update(): redraw from shared state. Called by the shell only.
export function update(){drawTL()}
