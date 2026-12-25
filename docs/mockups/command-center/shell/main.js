// Shell: owns the layout slots, mounts components, routes events and runs the clock.
// Components only talk to the shell through core/bus.js and run(); they never import each other.
// Layer: shell. Allowed imports: anything.
import * as island from "../components/island.js";
import * as status from "../components/status.js";
import * as command_bar from "../components/command-bar.js";
import * as path from "../components/path.js";
import * as timeline from "../components/timeline.js";
import * as inspector from "../components/inspector.js";
import * as budget from "../components/budget.js";
import * as needs from "../components/needs.js";
import * as terminal from "../components/terminal.js";
import {onRender,render,listeners} from "../core/bus.js";
import {S} from "../core/data.js";
import {step,tick} from "../core/sim.js";
import {$} from "../ui/dom.js";
import {toast,webRun} from "../ui/actions.js";
import {showSugg} from "../components/command-bar.js";
import {drawTui} from "../components/terminal.js";

// Render order matters only for paint; each component reads shared state on its own.
const COMPONENTS=[["island",island],["status",status],["command-bar",command_bar],["path",path],["timeline",timeline],["inspector",inspector],["budget",budget],["needs",needs],["terminal",terminal]];
for(const [slot,c] of COMPONENTS)c.mount(document.querySelector(`[data-slot="${slot}"]`));
onRender.push(()=>COMPONENTS.forEach(([,c])=>c.update()));
listeners.push(m=>toast(m));

// Global routing: any element with data-cmd runs that command; data-back closes the inspector.
document.addEventListener("click",e=>{const b=e.target.closest("[data-cmd]");if(b){const c=b.dataset.cmd;if(c.endsWith(" ")){$("cmd").value=c;$("cmd").focus();showSugg()}else webRun(c);return}
  if(e.target.closest("[data-back]")){S.req=null;render()}});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&S.req!=null&&!$("tui").contains(e.target)){S.req=null;render()}
  if(e.key==="/"&&!/INPUT|TEXTAREA/.test(document.activeElement.tagName)&&!$("tui").contains(e.target)){e.preventDefault();$("cmd").focus()}});

// One clock for the whole page.
setInterval(()=>{if(!step()){drawTui();return}
  status.update();path.update();terminal.update();if(tick%3===0){inspector.update();needs.update();island.update()}},1000);

// View switch: both, web page only, terminal only.
const V={"v-both":["",""],"v-web":["","hidden"],"v-term":["hidden",""]};
Object.keys(V).forEach(id=>$(id).addEventListener("click",()=>{Object.keys(V).forEach(o=>$(o).setAttribute("aria-pressed",o===id));$("web").hidden=!!V[id][0];$("term").hidden=!!V[id][1];render()}));
render();
