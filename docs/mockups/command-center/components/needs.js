// Needs you list and the event log.
// Layer: components. Allowed imports: core, ui (never another component).
import {AGENTS,EVENTS,MODELS,S,curModel,need,now} from "../core/data.js";
import {$,H,actB} from "../ui/dom.js";

export const template=`
    <div class="pnl"><div class="ph"><span class="lbl">Needs you</span></div><div id="needs"></div>
      <div class="ph" style="margin-top:14px"><span class="lbl">Events</span></div><ol class="events" id="events"></ol></div>`;
function drawNeeds(){const n=[];const pc=now.ctx;
  if(S.mode==="STOPPED")n.push(["Everything is stopped.","Start","start"]);
  if(S.mode==="UNLOADED")n.push(["No model loaded. The next request waits about 6 s.","Load "+S.model,"switch "+S.model]);
  const spill=need(curModel(),S.ctx)-16;if(!["STOPPED","UNLOADED"].includes(S.mode)&&spill>0)n.push([`At ${S.ctx/1024}K, about ${spill.toFixed(1)} GB of ${S.model} runs on CPU, so answers are slower.`,"Back to 32k","context 32k"]);
  if(S.mode!=="STOPPED"&&S.ctx<65536&&pc>=55)n.push([`Context is at ${pc}% of ${S.ctx/1024}K and fills in about ${Math.max(1,Math.round((85-pc)/4))} requests.`,"Reload at 64k","context 64k"]);
  if(S.mode!=="STOPPED"&&S.model!==MODELS[0].name)n.push([`${MODELS[0].name} passed the agent test and ran ${MODELS[0].speed} t/s here, vs ${curModel().speed} now.`,"Switch","switch "+MODELS[0].name]);
  const ow=AGENTS.find(a=>a.st==="not wired");if(ow&&S.mode!=="STOPPED")n.push([`${ow.name} is installed but not wired to the pass-through.`,"Set up","rewire "+ow.name.replace(" ","-")]);
  $("needs").innerHTML=n.length?n.map(([t,l,c])=>`<div class="need"><p>${H(t)}</p>${actB(l,c)}</div>`).join(""):`<p class="muted" style="margin:0">Nothing needs you. All healthy.</p>`;
  $("events").innerHTML=EVENTS.slice(0,14).map(e=>`<li><span class="muted">${e.t}</span><span class="lv ${e.lvl}">${e.lvl}</span><span>${H(e.txt)}</span></li>`).join("")}

// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
}
// update(): redraw from shared state. Called by the shell only.
export function update(){drawNeeds()}
