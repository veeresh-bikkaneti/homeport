// Command engine: every action is a typed command run through run(). No DOM.
// Layer: core. Allowed imports: core only.
import {emit,render} from "./bus.js";
import {AGENTS,MODELS,OTH,REQS,S,curModel,ev,fmt,need,now} from "./data.js";

const CMDS=[
 {k:"switch",args:()=>MODELS.map(m=>m.name),help:"load another model on this PC"},
 {k:"unload",help:"free the GPU now"},
 {k:"context",args:()=>["16k","32k","64k","128k"],help:"reload Ollama with this context size"},
 {k:"test",args:()=>["all",...MODELS.map(m=>m.name)],help:"live agent test, about 1 min a model"},
 {k:"keep",args:()=>["loaded","5m"],help:"keep the model loaded, or let it unload after 5 min"},
 {k:"reindex",help:"re-index project memory"},
 {k:"rewire",args:()=>AGENTS.map(a=>a.name.replace(" ","-")),help:"point an agent at the pass-through"},
 {k:"restart",args:()=>["ollama"],help:"restart Ollama (only if we started it)"},
 {k:"log",help:"open today's log file"},
 {k:"get",args:()=>["<model name>"],help:"download a model, asks first with size and disk"},
 {k:"stop",help:"stop everything gracefully"},
 {k:"start",help:"start everything again"},
 {k:"help",help:"list commands"}];
function complete(line){const p=line.replace(/^\s+/,"");const sp=p.indexOf(" ");
  if(sp<0)return CMDS.filter(c=>c.k.startsWith(p.toLowerCase())).map(c=>({full:c.k+(c.args?" ":""),c}));
  const c=CMDS.find(x=>x.k===p.slice(0,sp).toLowerCase());if(!c||!c.args)return[];const a=p.slice(sp+1).toLowerCase();
  return c.args().filter(x=>x.toLowerCase().startsWith(a)&&!x.startsWith("<")).map(x=>({full:c.k+" "+x,c}))}
const ask=(q,yes,no)=>({ask:{q,yes,no}});
function later(ms,fn){setTimeout(()=>{const m=fn();render();if(m)emit(m)},ms)}
function doLoad(m,why){S.mode="LOADING";S.model=m.name;REQS.forEach(r=>{if(r.st==="Live")r.st="Cut"});ev("ACT",`${why}: loading ${m.name}`);
  later(1600,()=>{S.mode="IDLE";now.speed=m.speed||4;now.vram=+Math.min(16,need(m,S.ctx)).toFixed(1);ev("INFO",`${m.name} loaded, ${fmt(S.ctx)} ctx`);
    later(3500,()=>{if(S.mode==="IDLE")S.mode="GEN"});return `${m.name} is loaded. Agents' next request uses it, no restart needed.`});
  return {msg:`Loading ${m.name}…`}}
function run(line){const p=line.trim();if(!p)return{msg:""};const [c0,...rest]=p.split(/\s+/),c=c0.toLowerCase(),a=rest.join(" ");
  const busy=S.mode==="GEN",stopped=S.mode==="STOPPED";
  if(stopped&&!["start","help","log"].includes(c))return{msg:"Everything is stopped. Type start first."};
  switch(c){
   case "switch":{if(!a)return{msg:"Switch to which model? Type switch and press Tab."};
     const m=MODELS.find(x=>x.name===a)||MODELS.find(x=>x.name.startsWith(a));
     if(!m)return{msg:`"${a}" isn't installed. Only models on this PC are listed. To download one, use get.`};
     if(m.name===S.model&&!["UNLOADED"].includes(S.mode))return{msg:`${m.name} is already loaded.`};
     if(m.fit==="spills")return ask(`${m.name} is ${m.size} GB and would run mostly on CPU here, so it will be slow. Load it anyway?`,()=>doLoad(m,"switch"));
     if(busy)return ask(`Claude Code is mid-answer. Switch to ${m.name} now and cut it off?`,()=>doLoad(m,"switch"),()=>({msg:"Kept going. Type switch again once the answer finishes."}));
     return doLoad(m,"switch")}
   case "unload":{if(S.mode==="UNLOADED")return{msg:"Nothing is loaded."};
     const go=()=>{S.mode="UNLOADED";REQS.forEach(r=>{if(r.st==="Live")r.st="Cut"});now.vram=OTH;ev("ACT",`unloaded ${S.model}, ${(need(curModel(),S.ctx)-OTH).toFixed(1)} GB VRAM freed`);return{msg:`Unloaded ${S.model}. The next request loads it again in about 6 s.`}};
     return busy?ask("Claude Code is mid-answer. Unload now and cut it off?",go):go()}
   case "context":{const v={"16k":16384,"32k":32768,"64k":65536,"128k":131072}[a.toLowerCase()];if(!v)return{msg:"Pick a size: context 16k, 32k, 64k or 128k."};
     if(v===S.ctx)return{msg:`Context is already ${a}.`};
     const fit=need(curModel(),v);
     return ask(`Reload at ${fmt(v)} tokens? Restarts Ollama (about 10 s)${busy?" and cuts off Claude Code's answer":""}. VRAM after: about ${fit.toFixed(1)} of 16 GB${fit>16?", so part spills to CPU":""}.`,()=>{S.ctx=v;S.mode="LOADING";ev("ACT",`restarting Ollama with OLLAMA_CONTEXT_LENGTH=${v}`);
       later(1800,()=>{S.mode="IDLE";now.ctx=Math.round(20426/v*100);now.vram=+Math.min(16,fit).toFixed(1);ev("INFO",`Ollama back, ${S.model} at ${fmt(v)} ctx`);return `Ollama is back with ${fmt(v)} context.`});return{msg:"Restarting Ollama…"}})}
   case "test":{if(a==="all")return ask(`Test all ${MODELS.length-1} models that fit? About 1 min each, and each one loads in turn.`,()=>{later(2200,()=>{ev("INFO","agent test done: 2 passed, 1 failed");return "Tested 3 models: gpt-oss:20b and qwen2.5:14b passed, qwen2.5-coder:7b failed."});return{msg:"Testing 3 models…"}});
     const m=a?MODELS.find(x=>x.name.startsWith(a)):curModel();if(!m)return{msg:`"${a}" isn't installed.`};
     later(1500,()=>{ev("INFO",`agent test passed: ${m.name}, 2 tool calls`);return `${m.name} passed: 2 tool calls in 41 s.`});return{msg:`Testing ${m.name}…`}}
   case "keep":{S.keep=a==="loaded"?"always":"5m";ev("ACT",`keep-alive set to ${S.keep}`);return{msg:S.keep==="always"?"The model stays loaded until you unload it.":"The model unloads after 5 idle minutes."}}
   case "reindex":{later(1200,()=>{ev("INFO","memory re-indexed, 415 docs, 3 changed");return "Memory re-indexed: 3 changed files, 415 docs."});return{msg:"Re-indexing memory…"}}
   case "rewire":{const ag=AGENTS.find(x=>x.name.replace(" ","-").toLowerCase()===a.toLowerCase());if(!ag)return{msg:"Rewire which agent? Press Tab."};
     return ask(`Point ${ag.name} at the pass-through? It writes ${ag.name}'s config and keeps a backup.`,()=>{ag.st="connected";ag.route="pass-through";ev("ACT",`${ag.name} now uses the pass-through`);return{msg:`${ag.name} is wired. Its next call shows up on the timeline.`}})}
   case "restart":return ask("Restart Ollama? It belongs to the Windows app, so we ask the app to restart it. About 10 s.",()=>{S.mode="LOADING";later(1800,()=>{S.mode="IDLE";return "Ollama restarted."});return{msg:"Restarting Ollama…"}});
   case "log":return{msg:"Opening today's log (sample)."};
   case "get":{if(!a||a.startsWith("<"))return{msg:"Get which model? Type its name, for example get qwen3:8b."};
     return ask(`Download ${a}? About 5.2 GB, 812 GB free on C:. Nothing downloads until you say yes.`,()=>({msg:`Sample: would start downloading ${a}.`}))}
   case "stop":return ask("Stop everything? Finishes answers in progress (up to 30 s), closes the pass-through, unloads the model, saves memory, frees the port.",()=>{S.mode="STOPPED";REQS.forEach(r=>{if(r.st==="Live")r.st="Done"});now.vram=OTH;ev("ACT","stopped cleanly, no processes left");return{msg:"Stopped. Nothing is left running. Type start to bring it back."}});
   case "start":{if(!stopped)return{msg:"Already running."};S.mode="LOADING";later(1500,()=>{S.mode="IDLE";now.vram=12.1;ev("INFO","command center up, Ollama found running");return "Running again."});return{msg:"Starting…"}}
   case "help":return{msg:"Commands: "+CMDS.map(c=>c.k).join(", ")+".",help:true};
   default:return{msg:`I don't know "${c0}". Type help, or start typing and press Tab.`}}}

/* ================= web page ================= */
export {CMDS,complete,ask,later,doLoad,run};
