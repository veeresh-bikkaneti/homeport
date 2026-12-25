// Sample-data simulator: one step per second. No DOM.
// Layer: core. Allowed imports: core only.
import {render} from "./bus.js";
import {REQS,S,clamp,curModel,ev,now,rnd} from "./data.js";

function simStep(){if(S.mode==="GEN"){S.liveLeft--;if(S.liveLeft<=0){S.mode="IDLE";S.idleFor=0;S.keepLeft=300;REQS.forEach(r=>{if(r.st==="Live")r.st="Done"});ev("INFO","answer delivered to Claude Code");render()}}
  else if(S.mode==="IDLE"){S.idleFor++;if(S.idleFor===9){const l=REQS[REQS.length-1];REQS.push({...l,ago:0.05,prompt:l.prompt+l.out+620,reused:l.prompt+l.out,out:40,st:"Live",read:0.5,write:40/18.4,dur:0.5+40/18.4});S.liveLeft=38;S.mode="GEN";
    now.ctx=Math.min(99,now.ctx+3);ev("INFO","Claude Code asked a new question");render()}}}
// step(): advance the sample data one tick. Returns false while the screen is frozen.
let tick=0;
function step(){tick++;if(S.frozen)return false;
  simStep();
  if(S.mode==="GEN"){now.speed=+clamp(now.speed+rnd(-.4,.4),curModel().speed-1.5,curModel().speed+1.5).toFixed(1);now.gpu=Math.round(clamp(now.gpu+rnd(-3,3),84,99));now.power=Math.round(clamp(now.power+rnd(-4,4),85,112));now.temp=Math.round(clamp(now.temp+rnd(-.6,.7),70,79));
    const l=REQS[REQS.length-1];if(l.st==="Live"&&tick%3===0)l.out+=55;}
  else{now.gpu=Math.round(rnd(2,6));now.temp=Math.round(clamp(now.temp-.3,52,80))}
  if(S.keep!=="always"&&S.mode==="IDLE"&&S.keepLeft>0)S.keepLeft--;
  return true}
export {simStep,tick,step};
