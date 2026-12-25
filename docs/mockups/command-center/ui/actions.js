// User-facing feedback: toast and running a command from the web page.
// Layer: ui. Allowed imports: core, ui.
import {render} from "../core/bus.js";
import {run} from "../core/commands.js";
import {$} from "./dom.js";

function toast(msg,a){const t=$("toast");t.textContent="";const p=document.createElement("span");p.textContent=a?a.q:msg;t.append(p);
  if(a){const y=document.createElement("button");y.className="yes";y.textContent="Yes";const n=document.createElement("button");n.textContent="Cancel";
    y.onclick=()=>{t.hidden=true;const r=a.yes();render();if(r&&r.msg)toast(r.msg)};n.onclick=()=>{t.hidden=true;const r=a.no&&a.no();if(r)toast(r.msg)};t.append(y,n);y.focus()}
  t.hidden=false;clearTimeout(toast.h);if(!a)toast.h=setTimeout(()=>t.hidden=true,4200)}
function webRun(line){const r=run(line);render();if(r.ask)toast("",r.ask);else if(r.msg)toast(r.msg)}
export {toast,webRun};
