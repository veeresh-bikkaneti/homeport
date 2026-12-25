// Command bar with suggestions, start-at-login and Stop all.
// Layer: components. Allowed imports: core, ui (never another component).
import {render} from "../core/bus.js";
import {CMDS,complete} from "../core/commands.js";
import {S,clamp,ev} from "../core/data.js";
import {toast,webRun} from "../ui/actions.js";
import {$,H} from "../ui/dom.js";

export const template=`
    <div class="cmd"><span class="kbd" aria-hidden="true">/</span>
      <input id="cmd" placeholder="Type a command: switch, unload, context 64k, test, stop" autocomplete="off" spellcheck="false" aria-label="Command" role="combobox" aria-expanded="false" aria-controls="sugg">
      <div id="sugg" class="sugg" role="listbox" hidden></div></div>
    <div class="life"><label class="tog"><input type="checkbox" id="atlogin" checked> Start at login</label><button class="btn danger" data-cmd="stop">Stop all</button></div>`;
let sIdx=0;
function showSugg(){const v=$("cmd").value,box=$("sugg");const list=v.trim()?complete(v):CMDS.map(c=>({full:c.k+(c.args?" ":""),c}));
  if(!list.length){box.hidden=true;$("cmd").setAttribute("aria-expanded","false");return}
  sIdx=clamp(sIdx,0,list.length-1);box.innerHTML=list.slice(0,9).map((x,i)=>`<button role="option" type="button" aria-selected="${i===sIdx}" data-full="${H(x.full)}"><code>${H(x.full.trim())}</code><small>${H(x.c.help)}</small></button>`).join("");
  box.hidden=false;$("cmd").setAttribute("aria-expanded","true")}
// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
  $("cmd").addEventListener("input",()=>{sIdx=0;showSugg()});
  $("cmd").addEventListener("focus",showSugg);
  $("cmd").addEventListener("blur",()=>setTimeout(()=>{$("sugg").hidden=true;$("cmd").setAttribute("aria-expanded","false")},150));
  $("sugg").addEventListener("mousedown",e=>{const b=e.target.closest("button");if(!b)return;e.preventDefault();$("cmd").value=b.dataset.full;if(b.dataset.full.endsWith(" "))showSugg();else{webRun(b.dataset.full);$("cmd").value="";$("sugg").hidden=true}});
  $("cmd").addEventListener("keydown",e=>{const opts=[...$("sugg").querySelectorAll("button")];
    if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();sIdx=clamp(sIdx+(e.key==="ArrowDown"?1:-1),0,Math.max(0,opts.length-1));showSugg()}
    else if(e.key==="Tab"&&opts[sIdx]&&!$("sugg").hidden){e.preventDefault();$("cmd").value=opts[sIdx].dataset.full;sIdx=0;showSugg()}
    else if(e.key==="Enter"){e.preventDefault();let v=$("cmd").value.trim();const exact=CMDS.some(c=>c.k===v.split(/\s+/)[0].toLowerCase());if(!exact&&opts[sIdx])v=opts[sIdx].dataset.full.trim();
      if(v){webRun(v);$("cmd").value="";$("sugg").hidden=true}}
    else if(e.key==="Escape"){$("cmd").value="";$("cmd").blur()}});
  $("atlogin").addEventListener("change",e=>{S.atlogin=e.target.checked;ev("ACT",S.atlogin?"start at login turned on":"start at login turned off");toast(S.atlogin?"Starts at Windows login, after Ollama.":"Won't start at login. run.py still starts it.");render()});}
// update(): redraw from shared state. Called by the shell only.
export function update(){}
export {showSugg};
