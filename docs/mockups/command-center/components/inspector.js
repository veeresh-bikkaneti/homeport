// Inspector for the selected stage or request.
// Layer: components. Allowed imports: core, ui (never another component).
import {AGENTS,MODELS,OTH,REQS,S,curModel,fmt,need,now,ser} from "../core/data.js";
import {$,H,actB,miniSpark} from "../ui/dom.js";

export const template=`
    <div class="pnl insp" id="insp" aria-live="polite"></div>`;
function drawInsp(){const el=$("insp");let h="";
  if(S.req!=null){const r=REQS[S.req],tot=r.read+r.write,t=new Date(Date.now()-r.ago*60000).toTimeString().slice(0,8);
    h=`<div class="lbl">Request · ${t}</div><h3>${H(r.agent)} · ${r.st==="Live"?"writing now":r.st==="Cut"?"cut off by the client":"finished"}</h3>
    <div class="read"><div><b>${fmt(r.prompt)}</b><small>prompt tokens</small></div><div><b>${Math.round(r.reused/r.prompt*100)}%</b><small>reused from cache</small></div><div><b>${fmt(r.out)}</b><small>answer tokens</small></div></div>
    <div class="lbl" style="margin-top:6px">Where the time went · ${tot.toFixed(1)} s</div>
    <div class="split"><span style="width:${r.read/tot*100}%;background:var(--blue)"></span><span style="width:${r.write/tot*100}%;background:var(--teal)"></span></div>
    <div class="legend"><span><i style="background:var(--blue)"></i>reading ${r.read.toFixed(1)} s at ${fmt(r.pf)} t/s</span><span><i style="background:var(--teal)"></i>writing ${r.write.toFixed(1)} s at ${r.dec} t/s</span></div>
    <dl class="kv"><dt>Endpoint</dt><dd>${r.agent==="Aider"?"/v1/chat/completions":"/api/chat"}</dd><dt>Model</dt><dd>qwen2.5:14b</dd><dt>Context after</dt><dd>${fmt(r.prompt+r.out)} / 32,768 (${Math.round((r.prompt+r.out)/327.68)}%)</dd></dl>
    <div class="acts"><button class="act" data-back="1">Back<code>Esc</code></button></div>`}
  else if(S.sel==="model"){const cm=curModel();
    h=`<div class="lbl">04 Model</div><h3>${H(S.model)} · ${S.ctx/1024}K context</h3>
    <div class="read"><div><b>${S.mode==="GEN"?now.speed:"-"}</b><small>t/s writing now</small></div><div><b>1,370</b><small>t/s reading prompts</small></div><div><b>${(need(cm,S.ctx)-OTH).toFixed(1)} GB</b><small>${need(cm,S.ctx)>16?"part on CPU":"in VRAM, all on GPU"}</small></div></div>
    <div class="acts">${actB("Unload","unload","warn")}${actB(S.keep==="always"?"Let it unload":"Keep loaded",S.keep==="always"?"keep 5m":"keep loaded")}${actB("Test this one","test")}</div>
    <div class="lbl" style="margin:14px 0 2px">Switch to · installed only · best first</div>`+
    MODELS.map((m,i)=>`<div class="mrow"><span class="rk">${i===0?"★":i+1}</span><div style="min-width:0"><div class="nm">${H(m.name)} <span class="muted" style="font-weight:400">${m.quant} · ${m.size} GB</span></div>
      <div class="chips"><span class="chip ${m.fit==="spills"?"r":m.fit==="tight"?"y":"g"}">${m.fitTxt}</span><span class="chip ${m.test==="pass"?"g":m.test==="fail"?"r":""}">${m.testTxt}</span>${m.tools?'<span class="chip g">tools</span>':'<span class="chip r">no tools</span>'}<span class="chip">${m.speed?m.speed+" t/s here · "+m.runs+" runs":"speed unknown"}</span></div></div>
      ${m.name===S.model&&!["UNLOADED","STOPPED"].includes(S.mode)?'<span class="chip g">loaded</span>':actB("Switch","switch "+m.name)}</div>`).join("")+
    `<p class="muted" style="font-size:.8rem;margin:8px 0 0">Ranked by fit, then the live agent test, tool support, and the speed measured on your requests. Code quality isn't measured.</p>
    <div class="acts">${actB("Test all","test all")}${actB("Get another model…","get ")}</div>`}
  else if(S.sel==="agents"){h=`<div class="lbl">01 Agents</div><h3>Who is calling the model</h3>`+
    AGENTS.map(a=>`<div class="mrow"><span class="rk">${a.st==="connected"?"●":"○"}</span><div style="min-width:0"><div class="nm">${H(a.name)}</div><div class="chips"><span class="chip">${H(a.route)}</span><span class="chip">last call ${H(a.last)}</span><span class="chip">${a.today} today</span><span class="chip ${a.st==="connected"?"g":a.st==="idle"?"":"y"}">${a.st}</span></div></div>
      ${a.st==="not wired"?actB("Set up","rewire "+a.name.replace(" ","-")):""}</div>`).join("")+
    `<dl class="kv"><dt>Memory index</dt><dd>fresh · 412 docs · 3 changed since 9:01</dd><dt>Last switch</dt><dd>wizard → Claude Code · HANDOFF.md carried</dd></dl><div class="acts">${actB("Re-index memory","reindex")}</div>`}
  else if(S.sel==="pass"){h=`<div class="lbl">02 Pass-through</div><h3>127.0.0.1:52818 → Ollama</h3>
    <div class="read"><div><b>40</b><small>requests today</small></div><div><b>91%</b><small>prompt reused, avg</small></div><div><b>${S.mode==="GEN"?1:0}</b><small>in flight</small></div></div>
    <dl class="kv"><dt>Native /api</dt><dd>34 · timings from Ollama</dd><dt>OpenAI /v1</dt><dd>6 · timed by the pass-through</dd><dt>Adds</dt><dd>under 1 ms a request (inferred)</dd></dl>
    <p class="muted" style="font-size:.85rem;margin:0">Agents talk to this port instead of 11434, so every call is logged and a model switch never breaks them.</p><div class="acts">${actB("Open today's log","log")}</div>`}
  else if(S.sel==="ollama"){h=`<div class="lbl">03 Ollama</div><h3>Running · owned by the Ollama Windows app</h3>
    <dl class="kv"><dt>Address</dt><dd>127.0.0.1:11434</dd><dt>Context</dt><dd>${fmt(S.ctx)} (OLLAMA_CONTEXT_LENGTH)</dd><dt>Keep-alive</dt><dd>${S.keep==="always"?"stays loaded":"5 min after the last request"}</dd><dt>Starts</dt><dd>at Windows login (Ollama's own login item)</dd></dl>
    <div class="lbl">Context size</div><div class="acts">${["16k","32k","64k","128k"].map(c=>actB(c+(S.ctx/1024+"k"===c?" (now)":""),"context "+c)).join("")}</div>
    <div class="acts">${actB(S.keep==="always"?"Let it unload":"Keep loaded",S.keep==="always"?"keep 5m":"keep loaded")}${actB("Restart Ollama","restart ollama","warn")}</div>`}
  else if(S.sel==="gpu"){const g=S.mode==="GEN";h=`<div class="lbl">05 GPU and system</div><h3>RTX 5000 Ada Laptop · 16 GB</h3>`+
    [["GPU load",(g?now.gpu:4)+" %",ser.gpu,0,100,"var(--blue)"],["Temp",now.temp+" °C",ser.temp,30,90,"var(--red)"],["Power",(g?now.power:19)+" W",ser.power,0,115,"var(--amber)"],["VRAM",now.vram+" GB",ser.vram,0,16,"var(--violet)"],["CPU",now.cpu+" %",ser.cpu,0,100,"var(--teal)"],["System RAM",now.ram+" GB",ser.ram,0,128,"var(--teal)"]]
    .map(([n,v,a,lo,hi,c])=>`<div class="mini"><span class="muted">${n}</span><b class="num">${v}</b>${miniSpark(a,lo,hi,c)}</div>`).join("")+
    `<dl class="kv"><dt>PCIe</dt><dd>Gen4 x16 now, max Gen4 x16</dd><dt>Source</dt><dd>Windows nvidia-smi.exe, every 1 s</dd></dl><p class="muted" style="font-size:.8rem;margin:0">Inside WSL, nvidia-smi can't report GPU load, so readings come from Windows.</p>`}
  el.innerHTML=h}
// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
}
// update(): redraw from shared state. Called by the shell only.
export function update(){drawInsp()}
