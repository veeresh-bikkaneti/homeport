// Terminal deck: the run.py --monitor view, keyboard driven.
// Layer: components. Allowed imports: core, ui (never another component).
import {listeners,render} from "../core/bus.js";
import {CMDS,complete,run} from "../core/commands.js";
import {EVENTS,LANES,MODELS,OTH,REQS,S,clamp,curModel,fmt,kvOf,need,now,ser} from "../core/data.js";
import {MODE,stations,storyLines} from "../core/derive.js";
import {tick} from "../core/sim.js";
import {$} from "../ui/dom.js";

export const template=`
  <div class="termbar"><i></i><i></i><i></i>&nbsp; PowerShell · python run.py --monitor</div>
  <pre class="tui" id="tui" tabindex="0" role="application" aria-label="Terminal command center. Type a command and press Enter, Tab completes or changes the drawer."></pre>
  <p class="muted" style="margin:0;font-size:.85rem">Click it, then type a command (<span class="mono">switch gpt</span>, Tab, Enter) or press Tab to change the drawer. Plain Python with ANSI colors, no extra packages: Windows Python ships without curses. Braille charts fall back to blocks if the font lacks braille (inferred). <span class="mono">q</span> closes the view; the server keeps running.</p>`;
const TW=118;let drawer=0,input="",tmsg="",tpend=null,hist=[],hi=-1;
const DR=["Island","Requests","Models","Budget","Hardware","Log"];
const sg=(t,c,dr)=>({t:String(t),c,dr}),L=l=>l.reduce((n,s)=>n+s.t.length,0),pad=(l,w)=>{const n=L(l);return n<w?[...l,sg(" ".repeat(w-n))]:l};
const meter=(f,w,c)=>{const n=clamp(Math.round(f*w*2),0,w*2),full=n>>1,half=n&1;return[sg("█".repeat(full)+(half?"▌":""),c),sg("░".repeat(w-full-half),"d")]};
const BL="▁▂▃▄▅▆▇█",blocks=(a,w,lo,hi,c)=>sg(a.slice(-w).map(v=>v==null?" ":BL[clamp(Math.round((v-lo)/(hi-lo)*7),0,7)]).join(""),c);
function braille(arr,cols,rows,lo,hi){const H4=rows*4,Wd=cols*2,g=Array.from({length:rows},()=>new Array(cols).fill(0)),bit=[[1,8],[2,16],[4,32],[64,128]];let prev=null;
  for(let x=0;x<Wd;x++){const f=x/(Wd-1)*(arr.length-1),i=Math.floor(f),a=arr[i],b=arr[Math.min(i+1,arr.length-1)];if(a==null||b==null){prev=null;continue}
    const v=a+(b-a)*(f-i),y=clamp(Math.round((1-(v-lo)/(hi-lo))*(H4-1)),0,H4-1),y0=prev==null?y:prev;
    for(let yy=Math.min(y0,y);yy<=Math.max(y0,y);yy++)g[yy>>2][x>>1]|=bit[yy&3][x&1];prev=y}
  return g.map(r=>r.map(c=>String.fromCharCode(0x2800+c)).join(""))}
function tHud(){const stc={GEN:"g",IDLE:"b",LOADING:"b",UNLOADED:"y",STOPPED:"r"}[S.mode],lamp={GEN:"●",IDLE:"●",LOADING:tick%2?"◐":"◓",UNLOADED:"○",STOPPED:"■"}[S.mode];
  return[[sg(" ◆ Homeport ","inv"),sg("  "),sg(S.model,"w"),sg(` · ${S.ctx/1024}K  `,"d"),sg(lamp+" "+MODE[S.mode].toUpperCase()+(S.mode==="GEN"?" "+now.speed+" t/s":""),stc),
    sg("   VRAM ","d"),...meter(now.vram/16,10,"p"),sg(` ${now.vram}/16 `,"w"),sg("  CTX ","d"),...meter(now.ctx/100,10,now.ctx>=85?"r":"y"),sg(` ${now.ctx}% `,"w"),
    sg(S.frozen?"  ❚❚ FROZEN ":"  ","y"),sg("  "+new Date().toTimeString().slice(0,8),"d")]]}
function tPath(){const ST=stations(),AW=8,on=S.mode==="GEN",TL=["Claude Code","proxy :52818","ollama :11434",S.model,"RTX 5000 Ada"];let top=[sg(" PATH  ","d")],bot=[sg("       ")],col=7;const wires=[];
  ST.forEach((s,i)=>{const label=TL[i],start=col;
    top.push(sg(label,s.dot==="off"||s.dot==="bad"?"d":s.dot==="warn"?"y":"w"));col+=label.length;
    if(i<ST.length-1){wires.push(top.length);top.push(sg(" "+"━".repeat(AW-3)+"▶ ","d"));col+=AW}
    const sub=s.v.slice(0,(i<ST.length-1?label.length+AW:40)-1);const cur=L(bot);if(start>cur)bot.push(sg(" ".repeat(start-cur)));bot.push(sg(sub,"d"))});
  if(on){const total=wires.length*(AW-3),p=tick%total,wi=Math.floor(p/(AW-3)),off=p%(AW-3),w=wires[wi];
    const t=top[w].t;top.splice(w,1,sg(t.slice(0,1+off),"d"),sg("●","g"),sg(t.slice(2+off),"d"))}
  return[top,bot]}
function tTimeline(){const C=90,lab=s=>sg(" "+s.padEnd(13).slice(0,13),"d"),out=[];
  const axis=new Array(C).fill(" ");["-30m","-20m","-10m"].forEach((t,i)=>{const p=i*30;for(let k=0;k<t.length;k++)axis[p+k]=t[k]});"now".split("").forEach((ch,k)=>axis[C-3+k]=ch);
  out.push([sg(" TIMELINE     ","w"),sg("│","d"),sg(axis.join(""),"d")]);
  LANES.forEach(ln=>{const cells=new Array(C).fill(null);REQS.filter(r=>r.agent===ln).forEach(r=>{const s0=Math.round((30-r.ago)/30*C),live=r.st==="Live",len=Math.max(1,Math.round((live?r.ago*60:r.dur)/20)),rl=Math.round(len*r.read/r.dur);
      for(let k=0;k<len&&s0+k<C;k++)cells[s0+k]=r.st==="Cut"?"y":k<rl?"b":live?"w":"g"});
    const l=[lab(ln),sg("│","d")];cells.forEach(c=>l.push(c?sg(c==="w"?(tick%2?"█":"▓"):"▆",c==="w"?"g":c):sg("·","d")));out.push(l)});
  const ml=new Array(C).fill(" ");const put=(ago,txt)=>{const p=Math.round((30-ago)/30*C);for(let k=0;k<txt.length&&p+k<C;k++)ml[p+k]=txt[k]};
  put(29.6,"◆ loaded "+S.model);put(19.2,"⇄ wizard→Claude Code");out.push([lab("model"),sg("│","d"),sg(ml.join(""),"p")]);
  [["speed","speed t/s",10,25,"g",S.mode==="GEN"?now.speed:"-"],["gpu","GPU %",0,100,"b",now.gpu],["vram","VRAM GB",0,16,"p",now.vram],["ctx","context %",0,100,"y",now.ctx]].forEach(([k,n,lo,hi,c,v])=>{
    const b=braille(ser[k],C,2,lo,hi);out.push([lab(n),sg("│","d"),sg(b[0],c)]);out.push([sg(" "+String(v).padStart(12)+" ","w"),sg("│","d"),sg(b[1],c)])});
  return out}
function tDrawer(){const out=[],tabs=[sg(" ─ ","d")];DR.forEach((d,i)=>{tabs.push(sg(` ${d} `,i===drawer?"inv":"d",i));tabs.push(sg(" "))});tabs.push(sg("Tab ▸ next ","d"));tabs.push(sg("─".repeat(Math.max(0,TW-L(tabs))),"d"));out.push(tabs);
  const d=DR[drawer];
  if(tpend==="help"){out.push([sg("  Commands","w")]);for(let i=0;i<CMDS.length;i+=2){const a=CMDS[i],b=CMDS[i+1];out.push([sg("  "+(a.k+(a.args?" …":"")).padEnd(12),"g"),sg(a.help.padEnd(44)),...(b?[sg((b.k+(b.args?" …":"")).padEnd(12),"g"),sg(b.help)]:[])])}}
  else if(d==="Island"){out.push(...tStoryDrawer())}
  else if(d==="Requests"){out.push([sg("  "+"TIME".padEnd(10)+"AGENT".padEnd(13)+"STATUS".padEnd(8)+"PROMPT".padStart(8)+"REUSED".padStart(8)+"OUT".padStart(7)+"   reading ▏writing".padEnd(40)+"TOTAL","d")]);
    const mx=Math.max(...REQS.slice(-7).map(q=>q.read+q.write));REQS.slice(-7).reverse().forEach(r=>{const tot=r.read+r.write,bw=Math.max(2,Math.round(tot/mx*30)),rb=Math.max(1,Math.round(r.read/tot*bw)),t=new Date(Date.now()-r.ago*60000).toTimeString().slice(0,8);
      out.push([sg("  "+t.padEnd(10),"d"),sg(r.agent.padEnd(13),"w"),sg((r.st==="Live"?"● live":r.st).padEnd(8),r.st==="Done"?"g":r.st==="Live"?"g":"y"),sg(fmt(r.prompt).padStart(8)+(Math.round(r.reused/r.prompt*100)+"%").padStart(8)+fmt(r.out).padStart(7)+"   "),
        sg("█".repeat(rb),"b"),sg("█".repeat(bw-rb),r.st==="Cut"?"y":"g"),sg(" ".repeat(39-bw)),sg(tot.toFixed(1).padStart(5)+" s","w")])})}
  else if(d==="Models"){out.push([sg("  "+"".padEnd(3)+"MODEL".padEnd(20)+"QUANT".padEnd(8)+"SIZE".padStart(8)+"   "+"FIT".padEnd(15)+"AGENT TEST".padEnd(26)+"TOOLS".padEnd(8)+"SPEED HERE","d")]);
    MODELS.forEach((m,i)=>{const ld=m.name===S.model&&!["UNLOADED","STOPPED"].includes(S.mode);out.push([sg("  "+(i===0?"★ ":(i+1)+" "),i===0?"y":"d"),sg(" "),sg(m.name.padEnd(20),ld?"g":"w"),sg(m.quant.padEnd(8)+(m.size+" GB").padStart(8)+"   "),
      sg(m.fitTxt.padEnd(15),m.fit==="spills"?"r":m.fit==="tight"?"y":"g"),sg(m.testTxt.padEnd(26),m.test==="pass"?"g":m.test==="fail"?"r":"d"),sg((m.tools?"yes":"no").padEnd(8),m.tools?"g":"r"),sg(m.speed?m.speed+" t/s ("+m.runs+")":"-"),sg(ld?"  ◀ loaded":"","g")])});
    out.push([sg("  rank: fits › agent test › tools › your measured speed   ","d"),sg("switch ","g"),sg("<Tab>","d"),sg("  test all  ","g"),sg("get <name>","g"),sg(" asks first","d")])}
  else if(d==="Budget"){const ld=!["UNLOADED","STOPPED"].includes(S.mode),m=curModel(),kv=ld?kvOf(m,S.ctx):0,w=ld?m.size:0,oth=OTH,C=64,c=v=>Math.round(v/16*C),T=w+kv+oth,sc=T>16?16/T:1,cw=c(w*sc),ck=c(kv*sc),co=Math.max(0,Math.min(c(oth*sc),C-cw-ck));
    out.push([sg("  VRAM     ","w"),sg("█".repeat(cw),"g"),sg("█".repeat(ck),"b"),sg("█".repeat(co),"d"),sg("░".repeat(Math.max(0,C-cw-ck-co)),"d"),sg(`  ${Math.min(16,T).toFixed(1)} / 16 GB`,"w"),sg(T>16?`  +${(T-16).toFixed(1)} GB on CPU`:"","r")]);
    out.push([sg("           "),sg("■ model "+w+"  ","g"),sg("■ context cache "+kv.toFixed(1)+"  ","b"),sg("■ other "+oth+"  ","d"),sg("░ free "+Math.max(0,16-w-kv-oth).toFixed(1),"d")]);
    const GW=104,mk=new Array(GW).fill(" "),mc=new Array(GW).fill("d"),rowsL=[[new Array(GW).fill(" "),new Array(GW).fill("d")],[new Array(GW).fill(" "),new Array(GW).fill("d")]],nx=[0,0];let ri=0;
    const ALL=MODELS.map(x=>({x,f:need(x,S.ctx)})).sort((a,b)=>a.f-b.f),OUT=ALL.filter(o=>o.f>16);ALL.filter(o=>o.f<=16).forEach(({x,f})=>{const over=false,p=Math.min(C-1,c(f)),col=x.name===S.model?"w":"d";
      mk[p]=over?"▶":"▲";mc[p]=col;const t=(over?"":"└ ")+x.name+(over?" "+Math.round(f)+" GB, mostly CPU":" "+f.toFixed(1)+" GB");
      if(nx[ri]>p)ri=1-ri;const [lb,lc]=rowsL[ri];let st=Math.max(p,nx[ri]);if(over)st=Math.max(nx[ri],GW-t.length);for(let k=0;k<t.length&&st+k<GW;k++){lb[st+k]=t[k];lc[st+k]=col}nx[ri]=st+t.length+2;ri=1-ri});
    out.push([sg("  fits?    "),...mk.map((ch,i)=>sg(ch,mc[i]))]);rowsL.forEach(([lb,lc])=>out.push([sg("           "),...lb.map((ch,i)=>sg(ch,lc[i]))]));if(OUT.length)out.push([sg("  won't fit ","r"),sg(OUT.map(o=>`${o.x.name} needs ${o.f.toFixed(1)} GB (${o.f-16<o.x.size*.25?"partly":"mostly"} on CPU)`).join(" · "),"r")]);
    const last=REQS[REQS.length-1],CC=64,q=v=>Math.round(v/S.ctx*CC),a=q(last.reused),b=q(last.prompt-last.reused),an=q(last.out),m85=Math.round(.85*CC);
    const ctxl=[sg("  CONTEXT  ","w")];for(let i=0;i<CC;i++)ctxl.push(i===m85?sg("┃","r"):i<a?sg("█","g"):i<a+b?sg("█","b"):i<a+b+an?sg("█","y"):sg("░","d"));ctxl.push(sg(`  ${now.ctx}% of ${S.ctx/1024}K · 85% in ~${Math.max(1,Math.round((85-now.ctx)/4))} requests`,"w"));out.push(ctxl);
    out.push([sg("  RAM      "),...meter(now.ram/128,32,"p"),sg(`  ${now.ram} / 128 GB`,"w")])}
  else if(d==="Hardware"){[["GPU load","gpu","%",0,100,"b"],["GPU temp","temp","°C",30,90,"r"],["Power","power","W",0,115,"y"],["CPU","cpu","%",0,100,"p"],["System RAM","ram","GB",0,128,"b"]].forEach(([n,k,u,lo,hi,c])=>{
      const a=ser[k],mn=Math.min(...a),mx=Math.max(...a),av=a.reduce((x,y)=>x+y,0)/a.length;
      out.push([sg("  "+n.padEnd(12),"w"),sg((now[k]+" "+u).padStart(9)+"  "),blocks(a,60,lo,hi,c),sg(`  min ${+mn.toFixed(1)}  avg ${+av.toFixed(1)}  max ${+mx.toFixed(1)}`,"d")])});
    out.push([sg("  PCIe        ","w"),sg("Gen4 x16".padStart(9)+"  "),sg("max Gen4 x16 · from Windows nvidia-smi.exe (WSL can't read GPU load)","d")])}
  else if(d==="Log"){EVENTS.slice(0,7).forEach(e=>out.push([sg("  "+e.t+"  ","d"),sg(e.lvl.padEnd(6),e.lvl==="WARN"?"y":e.lvl==="ACT"?"b":"g"),sg(e.txt)]))}
  while(out.length<9)out.push([sg("")]);return out}
function tPrompt(){const cand=input?complete(input)[0]:null,ghost=cand&&cand.full.startsWith(input)?cand.full.slice(input.length):"";
  const l=[sg(" › ","g"),sg(input,"w"),sg(" ","cur")];if(!input&&!tpend)l.push(sg("type a command, e.g. switch gpt  ·  Tab completes  ·  help","d"));else if(ghost)l.push(sg(ghost,"d"));
  return[l,[sg("   "+(tmsg||" "),tpend&&tpend.q?"y":"w")],[sg(" Enter run · Tab complete / next drawer · ↑ history · Space freeze · Esc clear · q close view (server keeps running)","d")]]}
const E=s=>s.replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));
function drawTui(){const el=$("tui");if(el.closest("[hidden]"))return;const rule=[sg("─".repeat(TW),"d")];
  const lines=[...tHud(),rule,...tPath(),rule,...tTimeline(),...tDrawer(),rule,...tPrompt()];
  el.innerHTML=lines.map(l=>l.map(s=>(s.c||s.dr!=null)?`<span${s.c?` class="${s.c}"`:""}${s.dr!=null?` data-dr="${s.dr}"`:""}>${E(s.t)}</span>`:E(s.t)).join("")).join("\n")}
function tRun(line){const r=run(line);hist.unshift(line);hi=-1;if(r.help){tpend="help";tmsg=r.msg}else if(r.ask){tpend=r.ask;tmsg=r.ask.q+"  y / n"}else{tpend=null;tmsg=r.msg}render()}
let tui;

/* ================= island story (plain words, shared with terminal) ================= */
function wrap(t,w){const out=[];let l="";t.split(" ").forEach(x=>{if((l+" "+x).trim().length>w){out.push(l);l=x}else l=(l+" "+x).trim()});if(l)out.push(l);return out}
function tIsland(){const pc=now.ctx,rows=Math.round(pc/25),open=!["UNLOADED","STOPPED"].includes(S.mode),gen=S.mode==="GEN",night=S.mode==="STOPPED";
  const nb=r=>r>=4-rows?(pc>=85?"r":"y"):"d";
  const base=[
   "                 SSS                        ",
   "     .*.         ||       .----.            ",
   "     | |     ____||____   |NNNN|            ",
   "     | |    /          \\  |NNNN|     |\\     ",
   "     | |    | WW    WW |  |NNNN|     | \\    ",
   "  ___|_|____|___[##]___|__|NNNN|___ _|__\\_  ",
   " ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ \\_____/~",
   "  lighthouse   workshop   notebook  Claude  "];
  const smokeAt=gen?[tick%3,(tick+1)%3,(tick+2)%3]:null;let nbRow=0;
  return base.map((line,li)=>{const segs=[];let nbr=line.includes("N")?nbRow++:-1;
    [...line].forEach((ch,ci)=>{let t=ch,c="d";
      if(ch==="S"){const k=ci-17;t=gen&&smokeAt[k]===0?"°":gen&&smokeAt[k]===1?"·":" ";c="w"}
      else if(ch==="*"){t=night?" ":"*";c="y"}
      else if(ch==="N"){t=nb(nbr)==="d"?"░":"▓";c=nb(nbr)}
      else if(ch==="W"){t=open?"▮":"▯";c=open?"y":"d"}
      else if(ch==="#"){c="p"}
      else if(ch==="~"){c=night?"d":"b"}
      else if(li===7){c="d"}
      else if("\\|/_".includes(ch)&&ci>=36){c="w"}
      else if(".-|_/\\".includes(ch))c=night?"d":"w";
      segs.push(sg(t,c))});return segs})}
function tStoryDrawer(){const art=tIsland(),txt=[];storyLines().forEach((x,i)=>{const hint=x.a?"  → "+x.a[1]:"",ws=wrap(x.n+". "+x.p,68-(i?0:0));
    ws.forEach((w,j)=>{const last=j===ws.length-1&&(w+hint).length<=68;txt.push(last&&hint?[sg(w,"w"),sg(hint,"g")]:[sg(w,"w")])});
    if(hint&&(ws[ws.length-1]+hint).length>68)txt.push([sg("  "+hint,"g")]);if(i===0)wrap("   "+x.s,68).forEach(w=>txt.push([sg(w,"d")]))});
  const out=[];for(let i=0;i<Math.max(art.length,txt.length);i++)out.push([...(art[i]||[sg(" ".repeat(44))]),sg("  "),...(txt[i]||[])]);
  out.push([sg("  Raw numbers: Tab to Requests, Models, Budget, Hardware. Island = plain words for the same readings.","d")]);return out}

/* ================= loop + views ================= */
// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
  listeners.push(m=>{tmsg=m;drawTui()});
  tui=$("tui");
  tui.addEventListener("click",e=>{const d=e.target.closest("[data-dr]");if(d){drawer=+d.dataset.dr;if(tpend==="help")tpend=null;drawTui()}tui.focus()});
  tui.addEventListener("keydown",e=>{if(e.ctrlKey||e.metaKey||e.altKey)return;const k=e.key;let h=true;
    if(tpend&&tpend.q){if(k==="y"||k==="Enter"){const a=tpend;tpend=null;const r=a.yes();tmsg=r&&r.msg||"";render()}else if(k==="n"||k==="Escape"){const a=tpend;tpend=null;const r=a.no&&a.no();tmsg=r?r.msg:"Cancelled.";drawTui()}else h=k.length===1;}
    else if(k==="Enter"){if(input.trim())tRun(input.trim());input=""}
    else if(k==="Tab"){if(input){const c=complete(input);if(c.length)input=c[0].full}else{drawer=(drawer+(e.shiftKey?DR.length-1:1))%DR.length;if(tpend==="help")tpend=null}}
    else if(k==="Backspace")input=input.slice(0,-1);
    else if(k==="Escape"){input="";tmsg="";if(tpend==="help")tpend=null}
    else if(k==="ArrowUp"){hi=Math.min(hi+1,hist.length-1);if(hist[hi])input=hist[hi]}
    else if(k==="ArrowDown"){hi=Math.max(hi-1,-1);input=hi<0?"":hist[hi]}
    else if(!input&&k===" "){S.frozen=!S.frozen}
    else if(!input&&k==="q"){tmsg="View closed. The server keeps running at 127.0.0.1:52817 (sample)."}
    else if(!input&&k==="?"){tpend="help"}
    else if(k.length===1)input+=k;
    else h=false;
    if(h){e.preventDefault();drawTui()}});}
// update(): redraw from shared state. Called by the shell only.
export function update(){drawTui()}
export {drawTui};
