// Sample data and shared state (S, now, series). Pure data, no DOM.
// Layer: core. Allowed imports: core only.

const rnd=(a,b)=>a+Math.random()*(b-a), clamp=(v,a,b)=>Math.max(a,Math.min(b,v)), fmt=n=>n==null?"-":Math.round(n).toLocaleString("en-US");
const MODELS=[ // already ranked: fits > passed agent test > tool support > measured speed
 {name:"gpt-oss:20b",quant:"MXFP4",size:14.0,kv:.8,fit:"tight",fitTxt:"fits, tight",test:"pass",testTxt:"agent test passed Nov 19",tools:true,speed:31,runs:6},
 {name:"qwen2.5:14b",quant:"Q4_K_M",size:9.0,kv:2.1,fit:"fits",fitTxt:"fits",test:"pass",testTxt:"agent test passed Nov 18",tools:true,speed:18.4,runs:41},
 {name:"qwen2.5-coder:7b",quant:"Q4_K_M",size:4.7,kv:1.8,fit:"fits",fitTxt:"fits",test:"fail",testTxt:"failed: no tool call",tools:false,speed:44,runs:3},
 {name:"qwen3-coder-next",quant:"q4_K_M",size:52,kv:3.0,fit:"spills",fitTxt:"mostly on CPU",test:"none",testTxt:"not tested",tools:true,speed:null,runs:0}];
const AGENTS=[{name:"Claude Code",route:"pass-through",last:"now",today:32,st:"connected"},{name:"Aider",route:"pass-through",last:"6 min ago",today:6,st:"connected"},
 {name:"wizard",route:"direct :11434",last:"27 min ago",today:2,st:"idle"},{name:"OpenCode",route:"not set up",last:"-",today:0,st:"not wired"}];
// requests: ago = minutes before now when it started
const REQS=[
 {ago:29.4,agent:"wizard",prompt:1840,reused:0,out:120,pf:1210,dec:19.6,st:"Done"},
 {ago:27.6,agent:"wizard",prompt:2210,reused:1800,out:90,pf:1290,dec:19.1,st:"Done"},
 {ago:18.6,agent:"Claude Code",prompt:9420,reused:0,out:640,pf:1380,dec:18.8,st:"Done"},
 {ago:16.2,agent:"Claude Code",prompt:11980,reused:9300,out:412,pf:1340,dec:18.5,st:"Done"},
 {ago:13.9,agent:"Claude Code",prompt:13400,reused:11900,out:980,pf:1360,dec:18.2,st:"Done"},
 {ago:11.5,agent:"Aider",prompt:4100,reused:0,out:388,pf:1300,dec:18.9,st:"Done"},
 {ago:10.2,agent:"Claude Code",prompt:15020,reused:13200,out:220,pf:1350,dec:18.6,st:"Done"},
 {ago:8.4,agent:"Claude Code",prompt:16100,reused:14800,out:1120,pf:1330,dec:18.1,st:"Done"},
 {ago:6.7,agent:"Aider",prompt:4560,reused:3900,out:150,pf:1310,dec:18.7,st:"Done"},
 {ago:5.1,agent:"Claude Code",prompt:17600,reused:16000,out:730,pf:1370,dec:18.3,st:"Cut"},
 {ago:3.3,agent:"Claude Code",prompt:18300,reused:16904,out:642,pf:1370,dec:18.4,st:"Done"},
 {ago:0.9,agent:"Claude Code",prompt:19212,reused:16904,out:1214,pf:1370,dec:18.4,st:"Live"}];
REQS.forEach(r=>{r.read=(r.prompt-r.reused)/r.pf;r.write=r.out/r.dec;r.dur=r.read+r.write;if(r.st==="Cut")r.dur*=.6});
const TLEV=[{ago:29.6,txt:"loaded qwen2.5:14b in 5.8 s",k:"load"},{ago:19.2,txt:"agent switch: wizard to Claude Code, HANDOFF.md carried",k:"switch"}];
const LANES=["Claude Code","Aider","wizard"];
const S={mode:"GEN",model:"qwen2.5:14b",ctx:32768,keep:"5m",keepLeft:252,frozen:false,sel:"model",req:null,atlogin:true};
const N=60, tAt=i=>30-i*0.5; // series sample i covers minutes-ago tAt(i)
const active=t=>REQS.some(r=>t<=r.ago&&t>=r.ago-r.dur/60-0.25);
const ser={speed:[],gpu:[],vram:[],ctx:[],power:[],temp:[],cpu:[],ram:[]};
(function build(){let temp=52;for(let i=0;i<N;i++){const t=tAt(i),a=active(t),loaded=t<29.6;
  ser.speed.push(a?+rnd(17.6,19.2).toFixed(1):(t<29.6?(ser.speed[ser.speed.length-1]??+rnd(18.6,19.6).toFixed(1)):null));ser.gpu.push(Math.round(a?rnd(86,99):rnd(2,8)));
  ser.vram.push(+(loaded?rnd(12.0,12.2):3.1).toFixed(1));ser.power.push(Math.round(a?rnd(88,110):rnd(17,24)));
  temp+=a?(77-temp)*.35:(56-temp)*.2;ser.temp.push(Math.round(temp+rnd(-1,1)));ser.cpu.push(Math.round(a?rnd(14,26):rnd(5,10)));ser.ram.push(+rnd(37.6,38.6).toFixed(1));
  const done=REQS.filter(r=>r.ago>=t);const lr=done[done.length-1];ser.ctx.push(lr?Math.round((lr.prompt+lr.out)/32768*100):0)}})();
const now={speed:18.4,gpu:94,vram:12.1,power:97,temp:74,cpu:21,ram:38.1,ctx:62};
const curModel=()=>MODELS.find(m=>m.name===S.model),OTH=1.0,kvOf=(m,c)=>m.kv*c/32768,need=(m,c)=>m.size+kvOf(m,c)+OTH;
const EVENTS=[];
const ev=(lvl,txt,ago)=>{const d=new Date(Date.now()-(ago||0)*60000);EVENTS.unshift({t:d.toTimeString().slice(0,8),lvl,txt});if(EVENTS.length>40)EVENTS.pop()};
[[29.7,"INFO","command center up on 127.0.0.1:52817, Ollama already running (Windows app)"],[29.6,"INFO","qwen2.5:14b loaded, 32,768 ctx, 100% on GPU, 5.8 s"],[19.2,"INFO","agent switch wizard to Claude Code, HANDOFF.md written, 4 memory hits"],
 [11.5,"INFO","Aider connected through the pass-through"],[5.1,"WARN","Claude Code closed a stream early"],[3.3,"INFO","prompt cache reused 92% for Claude Code"],[0.9,"INFO","request started, Claude Code, 19,212 prompt tokens"]].forEach(([a,l,t])=>ev(l,t,a));

/* ================= commands, shared by page and terminal ================= */
S.liveLeft=46;S.idleFor=0;
export {rnd,clamp,fmt,MODELS,AGENTS,REQS,TLEV,LANES,S,N,tAt,active,ser,now,curModel,OTH,kvOf,need,EVENTS,ev};
