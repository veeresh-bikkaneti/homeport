// Read-only views over state: labels, verdict, stations, island story. No DOM.
// Layer: core. Allowed imports: core only.
import {AGENTS,MODELS,S,curModel,need,now} from "./data.js";

const MODE={GEN:"Generating",IDLE:"Ready",LOADING:"Loading",UNLOADED:"Unloaded",STOPPED:"Stopped"};
function verdict(){const m=S.model;return{GEN:`${now.speed} t/s on ${m}, all on GPU, context ${now.ctx}%`,IDLE:`${m} loaded, waiting for the next request`,LOADING:`Loading ${m} into VRAM`,
  UNLOADED:"No model in memory. The next request loads it (about 6 s)",STOPPED:"Nothing running, port freed"}[S.mode]}
function stations(){const m=curModel(),on=S.mode!=="STOPPED",ld=!["UNLOADED","STOPPED"].includes(S.mode);
  return[
  {id:"agents",n:"01 AGENTS",t:"Claude Code",dot:on?"":"off",v:on?"2 connected":"-",s:"Aider idle · OpenCode not wired"},
  {id:"pass",n:"02 PASS-THROUGH",t:":52818",dot:on?"":"off",v:on?(S.mode==="GEN"?"1 in flight":"0 in flight"):"closed",s:"40 today · 91% prompt reused"},
  {id:"ollama",n:"03 OLLAMA",t:":11434",dot:on?"":"bad",v:on?`${S.ctx/1024}K ctx`:"left running",s:S.keep==="always"?"stays loaded":`unloads in ${Math.floor(S.keepLeft/60)}:${String(S.keepLeft%60).padStart(2,"0")} if idle`},
  {id:"model",n:"04 MODEL",t:S.model,dot:ld?(m.fit==="spills"?"warn":""):"warn",v:S.mode==="GEN"?`${now.speed} t/s`:MODE[S.mode],s:`${m.quant} · ${m.size} GB · prefill 1,370 t/s`},
  {id:"gpu",n:"05 GPU",t:"RTX 5000 Ada",dot:now.temp>84?"warn":"",v:`${S.mode==="GEN"?now.gpu:4}% · ${now.temp}°C`,s:`${S.mode==="GEN"?now.power:19} W of 115 · Gen4 x16`}]}
function storyLines(){const m=curModel(),pc=now.ctx,left=Math.max(1,Math.round((85-pc)/4)),fit=need(m,S.ctx),best=MODELS[0],L=[];
  const t=s=>s<60?`about ${s} seconds`:`about ${Math.round(s/60)} minute${s>=90?"s":""}`;
  if(S.mode==="STOPPED")return[{n:"1",c:"var(--red)",p:"Everything is switched off for the night.",s:"Nothing is running and nothing uses your graphics card.",a:["Start again","start"]}];
  if(S.mode==="GEN")L.push({n:"1",c:"var(--blue)",p:"Claude Code docked with a question, and the workshop is writing the answer.",s:`Done in ${t(S.liveLeft)}. Most of the question was already on file from earlier, so reading it took 2 seconds.`});
  else if(S.mode==="IDLE")L.push({n:"1",c:"var(--blue)",p:"The answer was delivered. The workshop is waiting for the next question.",s:S.keep==="always"?"It stays open until you close it.":`If no boat comes, it closes in ${Math.ceil(S.keepLeft/60)} minutes to free your graphics card.`});
  else if(S.mode==="LOADING")L.push({n:"1",c:"var(--blue)",p:`A new worker, ${m.name}, is moving into the workshop.`,s:"Takes a few seconds. Agents keep working; their next question goes to the new worker."});
  else if(S.mode==="UNLOADED")L.push({n:"1",c:"var(--amber)",p:"The workshop is closed to free your graphics card.",s:"It reopens by itself on the next question, which then waits about 6 seconds.",a:["Open it now","switch "+m.name]});
  L.push(pc<85?{n:"2",c:"var(--amber)",p:`The model's notebook is ${pc}% full.`,s:`About ${left} more questions before it starts forgetting the start of the chat.`,a:pc>=55&&S.ctx<65536?["Give it a bigger notebook","context 64k"]:null}
              :{n:"2",c:"var(--red)",p:`The notebook is ${pc}% full, so the model may forget the start of the chat.`,s:"A bigger notebook, or a fresh chat in your agent, fixes it.",a:["Bigger notebook","context 128k"]});
  if(S.mode!=="UNLOADED")L.push(fit<=16?{n:"3",c:"var(--teal)",p:`Everything fits on your graphics card, with room for ${(16-fit).toFixed(1)} GB more.`,s:now.temp>84?"It's running hot. Check the laptop's vents.":`It's warm (${now.temp}°C), which is normal while writing.`}
                         :{n:"3",c:"var(--red)",p:`The workshop is too big for your graphics card, so ${(fit-16).toFixed(1)} GB spills into slower memory.`,s:"Answers come slower until it fits again.",a:["Use a smaller notebook","context 32k"]});
  if(S.model!==best.name&&best.speed&&m.speed)L.push({n:"4",c:"var(--violet)",p:`A faster worker is on your PC: ${best.name}.`,s:`It answered about ${(best.speed/m.speed).toFixed(1)} times faster in your own tests, and passed the agent test.`,a:["Switch to it","switch "+best.name]});
  const ow=AGENTS.find(a=>a.st==="not wired");if(ow&&L.length<5)L.push({n:"5",c:"var(--muted)",p:`${ow.name} is on your PC but can't reach the island yet.`,s:"One step connects it.",a:["Connect it","rewire "+ow.name.replace(" ","-")]});
  return L}
export {MODE,verdict,stations,storyLines};
