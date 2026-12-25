// Request path: agent, pass-through, Ollama, model, GPU.
// Layer: components. Allowed imports: core, ui (never another component).
import {render} from "../core/bus.js";
import {S} from "../core/data.js";
import {stations} from "../core/derive.js";
import {$,H} from "../ui/dom.js";

export const template=`
  <div class="path" id="path" data-flow="on" role="group" aria-label="Request path, click a stage"></div>`;
function drawPath(){const el=$("path");el.dataset.flow=S.mode==="GEN"?"on":"off";el.textContent="";
  stations().forEach((s,i,a)=>{const b=document.createElement("button");b.className="st";b.setAttribute("aria-pressed",S.sel===s.id&&!S.req);b.dataset.st=s.id;
    b.innerHTML=`<div class="n">${s.n}</div><div class="t"><span class="dot ${s.dot}"></span><span>${H(s.t)}</span></div><div class="v">${H(s.v)}</div><div class="s">${H(s.s)}</div>${i<a.length-1?'<span class="wire"></span>':""}`;
    b.onclick=()=>{S.sel=s.id;S.req=null;render()};el.append(b)})}

/* timeline */
// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
}
// update(): redraw from shared state. Called by the shell only.
export function update(){drawPath()}
