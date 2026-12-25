// Status lamp and one-line verdict.
// Layer: components. Allowed imports: core, ui (never another component).
import {S} from "../core/data.js";
import {MODE,verdict} from "../core/derive.js";
import {$} from "../ui/dom.js";

export const template=`
    <div class="status" id="status" data-m="GEN"><span class="lamp" aria-hidden="true"></span><div style="min-width:0"><b id="sword">Generating</b><span id="verdict"></span></div></div>`;
function drawStatus(){const st=$("status");st.dataset.m=S.mode;$("sword").textContent=MODE[S.mode];$("verdict").textContent=verdict()}

/* command bar */
// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
}
// update(): redraw from shared state. Called by the shell only.
export function update(){drawStatus()}
