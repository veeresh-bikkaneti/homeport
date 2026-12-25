// Memory budget: VRAM split and model markers.
// Layer: components. Allowed imports: core, ui (never another component).
import {MODELS,OTH,REQS,S,curModel,fmt,kvOf,need,now} from "../core/data.js";
import {$,H} from "../ui/dom.js";

export const template=`
    <div class="pnl"><div class="ph"><span class="lbl">Memory budget</span><span class="muted" style="font-size:.8rem">markers: where each installed model would land</span></div><div id="budget"></div></div>`;
function drawBudget(){const ld=!["UNLOADED","STOPPED"].includes(S.mode),m=curModel(),kv=ld?+kvOf(m,S.ctx).toFixed(1):0,w=ld?m.size:0,oth=OTH,free=Math.max(0,16-w-kv-oth),P=v=>v/16*100;
  const tot=x=>+need(x,S.ctx).toFixed(1),fitM=MODELS.filter(x=>tot(x)<=16),outM=MODELS.filter(x=>tot(x)>16);
  const gh=fitM.map(x=>{const pos=tot(x);return `<span class="gh ${x.name===S.model?"cur":""} ${P(pos)>85?"r":P(pos)<12?"l":""}" style="left:${P(pos)}%">${H(x.name)} ${pos}</span>`});
  if(outM.length)gh.push("");const outNote=outM.map(x=>`${H(x.name)} needs about ${tot(x).toFixed(1)} GB, so it would run ${tot(x)-16<x.size*.25?"partly":"mostly"} on CPU.`).join(" ");
  const c=S.ctx,last=REQS[REQS.length-1],reused=last.reused,neu=last.prompt-last.reused,ans=last.out,used=reused+neu+ans,pc=Math.round(used/c*100),Q=v=>v/c*100;
  $("budget").innerHTML=`<div class="bud"><div class="row"><b>VRAM</b><span class="num">${Math.min(16,w+kv+oth).toFixed(1)} / 16 GB${w+kv+oth>16?` <span style="color:var(--red)">+${(w+kv+oth-16).toFixed(1)} GB on CPU</span>`:""}</span></div>
    <div class="stack" role="img" aria-label="VRAM: model ${w} GB, context cache ${kv} GB, other apps ${oth} GB, free ${free.toFixed(1)} GB">
      <span style="width:${P(w)}%;background:var(--teal)"></span><span style="width:${P(kv)}%;background:var(--blue)"></span><span style="width:${P(oth)}%;background:var(--ghost)"></span></div>
    <div class="legend"><span><i style="background:var(--teal)"></i>model ${w} GB</span><span><i style="background:var(--blue)"></i>context cache ${kv} GB</span><span><i style="background:var(--ghost)"></i>other apps ${oth} GB</span><span><i style="background:var(--grid);outline:1px solid var(--line)"></i>free ${free.toFixed(1)} GB</span></div>
    <div class="ghosts" style="margin-top:6px">${gh.join("")}</div>${outNote?`<p class="muted" style="margin:0;font-size:.8rem">${outNote}</p>`:""}</div>
   <div class="bud"><div class="row"><b>Context</b><span class="num">${fmt(used)} / ${fmt(c)} · ${pc}%</span></div>
    <div class="stack"><span style="width:${Q(reused)}%;background:var(--teal)"></span><span style="width:${Q(neu)}%;background:var(--blue)"></span><span style="width:${Q(ans)}%;background:var(--amber)"></span><span class="mark85" style="left:85%"></span></div>
    <div class="legend"><span><i style="background:var(--teal)"></i>reused ${fmt(reused)}</span><span><i style="background:var(--blue)"></i>new ${fmt(neu)}</span><span><i style="background:var(--amber)"></i>answer ${fmt(ans)}</span><span><i style="background:var(--red)"></i>85% warn</span></div>
    <p style="margin:6px 0 0;font-size:.88rem">${pc<85?`At this pace it reaches 85% in about ${Math.max(1,Math.round((85-pc)/4))} requests.`:"Over 85%: answers may start losing early context."}</p></div>
   <div class="bud" style="margin:0"><div class="row"><b>System RAM</b><span class="num">${now.ram} / 128 GB</span></div><div class="stack" style="height:10px"><span style="width:${now.ram/128*100}%;background:var(--violet)"></span></div></div>`}

/* needs you + events */
// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
}
// update(): redraw from shared state. Called by the shell only.
export function update(){drawBudget()}
