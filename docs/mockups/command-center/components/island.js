// Island: the plain-words picture of the setup.
// Layer: components. Allowed imports: core, ui (never another component).
import {S,now} from "../core/data.js";
import {storyLines} from "../core/derive.js";
import {$,H,actB} from "../ui/dom.js";

export const template=`
  <div class="pnl">
    <div class="ph"><span class="lbl">Your setup as an island · plain words</span><span class="muted" style="font-size:.8rem">the numbers are further down</span></div>
    <div class="isl">
      <svg id="island" data-m="GEN" viewBox="0 0 900 320" role="img" aria-label="Your setup drawn as an island: boats are coding agents, the lighthouse logs every visit, the workshop is the AI model, the glow is the graphics card working, the tower is the model's notebook">
        <defs><linearGradient id="skyg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--sky1)"/><stop offset="1" style="stop-color:var(--sky2)"/></linearGradient>
          <radialGradient id="halog"><stop offset="0" style="stop-color:var(--halo);stop-opacity:.45"/><stop offset=".5" style="stop-color:var(--halo);stop-opacity:.12"/><stop offset="1" style="stop-color:var(--halo);stop-opacity:0"/></radialGradient><radialGradient id="glowg"><stop offset="0" stop-color="#ffb347" stop-opacity=".9"/><stop offset="1" stop-color="#ffb347" stop-opacity="0"/></radialGradient></defs>
        <g class="scene">
        <path fill="var(--sky1)" d="M0 0 L134.1 0 L0 65.7ZM134.1 0 L110.2 70.2 L0 65.7ZM134.1 0 L268.6 0 L258.4 67.9ZM134.1 0 L258.4 67.9 L110.2 70.2ZM268.6 0 L463.6 0 L258.4 67.9ZM463.6 0 L411.3 56.9 L258.4 67.9ZM463.6 0 L561.5 0 L593.2 80.5ZM463.6 0 L593.2 80.5 L411.3 56.9ZM561.5 0 L753.2 0 L593.2 80.5ZM753.2 0 L716.1 61.1 L593.2 80.5ZM753.2 0 L900 0 L900 74.1ZM753.2 0 L900 74.1 L716.1 61.1Z"/>
        <path fill="var(--sky2)" d="M0 65.7 L110.2 70.2 L156.9 136.7ZM0 65.7 L156.9 136.7 L0 154.3ZM110.2 70.2 L258.4 67.9 L156.9 136.7ZM258.4 67.9 L342.9 125.5 L156.9 136.7ZM258.4 67.9 L411.3 56.9 L482.3 133.3ZM258.4 67.9 L482.3 133.3 L342.9 125.5ZM411.3 56.9 L593.2 80.5 L482.3 133.3ZM593.2 80.5 L568 127.8 L482.3 133.3ZM593.2 80.5 L716.1 61.1 L732.8 150.1ZM593.2 80.5 L732.8 150.1 L568 127.8ZM716.1 61.1 L900 74.1 L732.8 150.1ZM900 74.1 L900 129.8 L732.8 150.1Z"/>
        <path fill="var(--sky3)" d="M0 154.3 L156.9 136.7 L0 214ZM156.9 136.7 L157.3 214 L0 214ZM156.9 136.7 L342.9 125.5 L312.5 214ZM156.9 136.7 L312.5 214 L157.3 214ZM342.9 125.5 L482.3 133.3 L312.5 214ZM482.3 133.3 L438.5 214 L312.5 214ZM482.3 133.3 L568 127.8 L604.3 214ZM482.3 133.3 L604.3 214 L438.5 214ZM568 127.8 L732.8 150.1 L604.3 214ZM732.8 150.1 L710.7 214 L604.3 214ZM732.8 150.1 L900 129.8 L900 214ZM732.8 150.1 L900 214 L710.7 214Z"/>
        <path fill="#fff" opacity=".025" d="M0 0 L134.1 0 L0 65.7ZM258.4 67.9 L482.3 133.3 L342.9 125.5ZM156.9 136.7 L312.5 214 L157.3 214ZM342.9 125.5 L482.3 133.3 L312.5 214Z"/>
        <path fill="#fff" opacity=".05" d="M134.1 0 L268.6 0 L258.4 67.9ZM0 65.7 L156.9 136.7 L0 154.3ZM110.2 70.2 L258.4 67.9 L156.9 136.7ZM258.4 67.9 L411.3 56.9 L482.3 133.3ZM482.3 133.3 L604.3 214 L438.5 214ZM732.8 150.1 L710.7 214 L604.3 214Z"/>
        <path fill="#000" opacity=".05" d="M463.6 0 L593.2 80.5 L411.3 56.9ZM753.2 0 L900 74.1 L716.1 61.1ZM0 65.7 L110.2 70.2 L156.9 136.7ZM593.2 80.5 L568 127.8 L482.3 133.3ZM716.1 61.1 L900 74.1 L732.8 150.1ZM156.9 136.7 L157.3 214 L0 214ZM568 127.8 L732.8 150.1 L604.3 214Z"/>
        <path fill="#000" opacity=".09" d="M134.1 0 L258.4 67.9 L110.2 70.2ZM463.6 0 L561.5 0 L593.2 80.5ZM561.5 0 L753.2 0 L593.2 80.5ZM753.2 0 L900 0 L900 74.1ZM593.2 80.5 L732.8 150.1 L568 127.8ZM0 154.3 L156.9 136.7 L0 214ZM482.3 133.3 L568 127.8 L604.3 214ZM732.8 150.1 L900 129.8 L900 214ZM732.8 150.1 L900 214 L710.7 214Z"/>
        <g fill="var(--star)"><circle class="star tw" cx="44.5" cy="96.2" r="1.4"/><circle class="star" cx="514.3" cy="123.6" r="1"/><circle class="star" cx="621.9" cy="86.5" r="1.2"/><circle class="star" cx="411.5" cy="118.9" r="1.6"/><circle class="star" cx="427.2" cy="95.7" r="0.8"/><circle class="star tw" cx="627.3" cy="93.4" r="1.6"/><circle class="star" cx="349.5" cy="96.3" r="0.7"/><circle class="star" cx="416.3" cy="30.2" r="0.8"/><circle class="star" cx="61.9" cy="109.4" r="0.8"/><circle class="star tw" cx="227.9" cy="59.6" r="1.5"/><circle class="star" cx="80.9" cy="67.3" r="1.2"/><circle class="star" cx="787.4" cy="116.1" r="1.5"/><circle class="star" cx="255" cy="62.8" r="1"/><circle class="star" cx="788.1" cy="134.4" r="0.8"/><circle class="star tw" cx="165.1" cy="38.6" r="0.9"/><circle class="star" cx="436.8" cy="85.8" r="0.9"/><circle class="star" cx="13.6" cy="63.3" r="1"/><circle class="star" cx="508.4" cy="133.8" r="1.3"/><circle class="star" cx="463.6" cy="89.5" r="1.3"/><circle class="star tw" cx="57.5" cy="126.7" r="1.4"/><circle class="star" cx="779.6" cy="113.3" r="1.1"/><circle class="star" cx="361.1" cy="21.7" r="1.3"/><circle class="star" cx="64.8" cy="16.9" r="0.9"/><circle class="star" cx="152.8" cy="52.9" r="0.7"/><circle class="star tw" cx="10.2" cy="28" r="0.8"/><circle class="star" cx="330" cy="11.4" r="1.5"/><circle class="star" cx="550.4" cy="27.6" r="0.9"/><circle class="star" cx="315.7" cy="56.1" r="0.8"/><circle class="star" cx="757.1" cy="139.1" r="1.1"/><circle class="star tw" cx="435.8" cy="19.3" r="0.8"/><circle class="star" cx="311.5" cy="42.9" r="1.4"/><circle class="star" cx="152.1" cy="11" r="1.6"/><circle class="star" cx="474.9" cy="27.4" r="1.2"/></g>
        <circle cx="770" cy="64" r="70" fill="url(#halog)"/>
        <polygon fill="var(--moon)" points="790.3,72.4 778.4,84.3 761.6,84.3 749.7,72.4 749.7,55.6 761.6,43.7 778.4,43.7 790.3,55.6"/>
        <polygon fill="#000" opacity=".07" points="761.6,84.3 749.7,72.4 749.7,55.6 761.6,43.7 762,64"/>
        <polygon fill="#fff" opacity=".25" points="790.3,55.6 790.3,72.4 776,60"/>
        <polygon fill="var(--m3)" points="0,214 0,206 110,132 146,214"/>
        <polygon fill="var(--m4)" points="110,132 230,200 230,214 146,214"/>
        <polygon fill="#fff" opacity=".08" points="110,132 131.6,156.6 119.6,159.9"/>
        <polygon fill="var(--m3)" points="560,214 560,214 700,138 748,214"/>
        <polygon fill="var(--m4)" points="700,138 860,206 860,214 748,214"/>
        <polygon fill="#fff" opacity=".08" points="700,138 728.8,160.8 712.8,163.8"/>
        <polygon fill="var(--m1)" points="0,214 0,214 70,176 88,214"/>
        <polygon fill="var(--m2)" points="70,176 130,200 130,214 88,214"/>
        <polygon fill="#fff" opacity=".08" points="70,176 80.8,187.4 74.8,188.9"/>
        <polygon fill="var(--m1)" points="130,214 130,200 196,158 215.8,214"/>
        <polygon fill="var(--m2)" points="196,158 262,208 262,214 215.8,214"/>
        <polygon fill="#fff" opacity=".08" points="196,158 207.9,174.8 201.3,177"/>
        <polygon fill="var(--m1)" points="262,214 262,208 330,188 351,214"/>
        <polygon fill="var(--m2)" points="330,188 400,214 400,214 351,214"/>
        <polygon fill="#fff" opacity=".08" points="330,188 342.6,195.8 335.6,196.8"/>
        <polygon fill="var(--m1)" points="560,214 560,214 640,182 658,214"/>
        <polygon fill="var(--m2)" points="640,182 700,200 700,214 658,214"/>
        <polygon fill="#fff" opacity=".08" points="640,182 650.8,191.6 644.8,192.9"/>
        <polygon fill="var(--m1)" points="700,214 700,200 780,170 816,214"/>
        <polygon fill="var(--m2)" points="780,170 900,200 900,214 816,214"/>
        <polygon fill="#fff" opacity=".08" points="780,170 801.6,183.2 789.6,185"/>
        <rect class="hz" x="0" y="211" width="900" height="3" fill="var(--halo)" opacity=".35"/>
        <path fill="var(--sea1)" d="M0 214 L83.6 214 L0 234.7ZM83.6 214 L128.3 240.5 L0 234.7ZM83.6 214 L226.7 214 L241.7 237.3ZM83.6 214 L241.7 237.3 L128.3 240.5ZM226.7 214 L366.7 214 L241.7 237.3ZM366.7 214 L321.4 245 L241.7 237.3ZM366.7 214 L471.8 214 L479.1 245.6ZM366.7 214 L479.1 245.6 L321.4 245ZM471.8 214 L573.8 214 L479.1 245.6ZM573.8 214 L580.4 245.1 L479.1 245.6ZM573.8 214 L660.7 214 L689.4 235.6ZM573.8 214 L689.4 235.6 L580.4 245.1ZM660.7 214 L780 214 L689.4 235.6ZM780 214 L789.1 237.7 L689.4 235.6ZM780 214 L900 214 L900 232.5ZM780 214 L900 232.5 L789.1 237.7Z"/>
        <path fill="var(--sea2)" d="M0 234.7 L128.3 240.5 L98.8 268.1ZM0 234.7 L98.8 268.1 L0 264.4ZM128.3 240.5 L241.7 237.3 L98.8 268.1ZM241.7 237.3 L236.6 279.3 L98.8 268.1ZM241.7 237.3 L321.4 245 L334.8 279ZM241.7 237.3 L334.8 279 L236.6 279.3ZM321.4 245 L479.1 245.6 L334.8 279ZM479.1 245.6 L479.3 279.3 L334.8 279ZM479.1 245.6 L580.4 245.1 L553.9 267.5ZM479.1 245.6 L553.9 267.5 L479.3 279.3ZM580.4 245.1 L689.4 235.6 L553.9 267.5ZM689.4 235.6 L658.6 267.1 L553.9 267.5ZM689.4 235.6 L789.1 237.7 L770.3 274ZM689.4 235.6 L770.3 274 L658.6 267.1ZM789.1 237.7 L900 232.5 L770.3 274ZM900 232.5 L900 278.4 L770.3 274Z"/>
        <path fill="var(--sea3)" d="M0 264.4 L98.8 268.1 L0 320ZM98.8 268.1 L132.4 320 L0 320ZM98.8 268.1 L236.6 279.3 L223.8 320ZM98.8 268.1 L223.8 320 L132.4 320ZM236.6 279.3 L334.8 279 L223.8 320ZM334.8 279 L347.2 320 L223.8 320ZM334.8 279 L479.3 279.3 L468 320ZM334.8 279 L468 320 L347.2 320ZM479.3 279.3 L553.9 267.5 L468 320ZM553.9 267.5 L537.1 320 L468 320ZM553.9 267.5 L658.6 267.1 L684.6 320ZM553.9 267.5 L684.6 320 L537.1 320ZM658.6 267.1 L770.3 274 L684.6 320ZM770.3 274 L812.6 320 L684.6 320ZM770.3 274 L900 278.4 L900 320ZM770.3 274 L900 320 L812.6 320Z"/>
        <path fill="#fff" opacity=".025" d="M366.7 214 L479.1 245.6 L321.4 245ZM780 214 L789.1 237.7 L689.4 235.6ZM128.3 240.5 L241.7 237.3 L98.8 268.1ZM98.8 268.1 L132.4 320 L0 320ZM98.8 268.1 L236.6 279.3 L223.8 320ZM334.8 279 L347.2 320 L223.8 320ZM658.6 267.1 L770.3 274 L684.6 320Z"/>
        <path fill="#fff" opacity=".05" d="M83.6 214 L128.3 240.5 L0 234.7ZM83.6 214 L241.7 237.3 L128.3 240.5ZM780 214 L900 232.5 L789.1 237.7ZM0 234.7 L128.3 240.5 L98.8 268.1ZM0 234.7 L98.8 268.1 L0 264.4ZM241.7 237.3 L236.6 279.3 L98.8 268.1ZM479.1 245.6 L479.3 279.3 L334.8 279ZM689.4 235.6 L770.3 274 L658.6 267.1ZM0 264.4 L98.8 268.1 L0 320ZM479.3 279.3 L553.9 267.5 L468 320ZM553.9 267.5 L658.6 267.1 L684.6 320ZM553.9 267.5 L684.6 320 L537.1 320ZM770.3 274 L900 278.4 L900 320Z"/>
        <path fill="#000" opacity=".05" d="M366.7 214 L471.8 214 L479.1 245.6ZM689.4 235.6 L789.1 237.7 L770.3 274ZM770.3 274 L812.6 320 L684.6 320ZM770.3 274 L900 320 L812.6 320Z"/>
        <path fill="#000" opacity=".09" d="M83.6 214 L226.7 214 L241.7 237.3ZM226.7 214 L366.7 214 L241.7 237.3ZM573.8 214 L580.4 245.1 L479.1 245.6ZM573.8 214 L660.7 214 L689.4 235.6ZM573.8 214 L689.4 235.6 L580.4 245.1ZM241.7 237.3 L334.8 279 L236.6 279.3ZM580.4 245.1 L689.4 235.6 L553.9 267.5ZM553.9 267.5 L537.1 320 L468 320Z"/>
        <g fill="var(--moon)"><polygon class="glint" style="animation-delay:0s" points="755,222 785,220.5 779,224.5 759,225"/><polygon class="glint" style="animation-delay:0.4s" points="763.2,236 785.2,234.5 779.2,238.5 767.2,239"/><polygon class="glint" style="animation-delay:0.8s" points="754.2,252 780.2,250.5 774.2,254.5 758.2,255"/><polygon class="glint" style="animation-delay:1.2s" points="762.7,270 778.7,268.5 772.7,272.5 766.7,273"/><polygon class="glint" style="animation-delay:1.6s" points="769.3,292 781.3,290.5 775.3,294.5 773.3,295"/></g>
        <polygon fill="#000" opacity=".22" points="176,266 626,262 600,282 220,284"/>
        <polygon fill="var(--sand)" points="140,234 196,256 612,254 656,228 664,244 606,266 188,268"/>
        <polygon fill="#000" opacity=".18" points="188,268 606,266 664,244 612,254 196,256"/>
        <polygon fill="var(--g1)" points="150,232 214,184 330,166 452,170 566,186 646,228 604,252 200,254"/>
        <polygon fill="var(--g3)" points="214,184 330,166 300,214"/><polygon fill="var(--g3)" opacity=".7" points="452,170 566,186 520,222"/>
        <polygon fill="var(--g2)" points="150,232 214,184 300,214 200,254"/><polygon fill="var(--g4)" points="520,222 566,186 646,228 604,252"/>
        <polygon fill="var(--g2)" opacity=".6" points="300,214 520,222 604,252 200,254"/><polygon fill="#fff" opacity=".08" points="330,166 452,170 396,196"/>
        <ellipse class="glow" cx="396" cy="214" rx="96" ry="22" fill="url(#glowg)"/>
        <!-- lighthouse = pass-through -->
        <polygon class="beam lamp" points="230,175 120,150 120,200" fill="#fff3b0" opacity=".35"/>
        <polygon points="221,184 239,184 244,236 216,236" fill="var(--tower)"/><polygon points="219,200 241,200 242,210 218,210" fill="#c4553b"/><polygon points="217,220 243,220 244,230 216,230" fill="#c4553b"/>
        <rect class="lamp" x="222" y="170" width="16" height="13" rx="2" fill="#ffd25e"/><polygon points="218,170 242,170 230,160" fill="#c4553b"/>
        <!-- workshop = model -->
        <rect x="420" y="112" width="14" height="30" fill="#6b5a4a"/>
        <circle class="smoke" cx="427" cy="104" r="7" fill="#e9eef0"/><circle class="smoke" cx="427" cy="104" r="7" fill="#e9eef0"/><circle class="smoke" cx="427" cy="104" r="7" fill="#e9eef0"/>
        <rect x="342" y="150" width="108" height="62" fill="var(--wall)"/>
        <polygon points="330,152 396,110 462,152" fill="var(--roof)"/><polygon points="396,110 462,152 430,152" fill="#000" opacity=".12"/>
        <rect class="win" x="356" y="164" width="22" height="18" rx="2"/><rect class="win" x="414" y="164" width="22" height="18" rx="2"/>
        <rect x="386" y="182" width="20" height="30" rx="2" fill="#7a4b2a"/>
        <g class="closed"><rect x="364" y="186" width="64" height="18" rx="3" fill="#c4553b"/><text x="396" y="199" text-anchor="middle" style="stroke-width:0">CLOSED</text></g>
        <!-- notebook tower = context -->
        <rect x="500" y="118" width="40" height="96" rx="5" fill="var(--wall)" stroke="#6b5a4a" stroke-width="2"/>
        <rect id="nbfill" x="504" y="152" width="32" height="58" rx="3" fill="#e3a43a"/>
        <line x1="498" x2="542" y1="132" y2="132" stroke="#c4553b" stroke-width="2" stroke-dasharray="4 3"/>
        <polygon points="262,186 276,152 290,186" fill="var(--g3)"/><polygon points="468,176 482,140 496,176" fill="var(--g2)"/><polygon points="586,216 598,186 610,216" fill="var(--g3)"/>
        <!-- dock + boats = agents -->
        <rect x="606" y="236" width="96" height="6" fill="#7a4b2a"/><rect x="620" y="242" width="4" height="12" fill="#5c381f"/><rect x="686" y="242" width="4" height="12" fill="#5c381f"/>
        <g class="bob"><polygon points="664,250 716,250 708,262 672,262" fill="var(--hull)"/><polygon points="690,206 690,248 716,248" fill="var(--sail)"/><polygon points="688,212 688,248 668,248" fill="#ffcf6b"/></g>
        <g class="bob b2" id="aiderBoat"><polygon points="768,282 806,282 800,291 774,291" fill="var(--hull)"/><polygon points="787,252 787,280 806,280" fill="var(--sail)"/></g>
        <g class="bob b3" opacity=".6"><polygon points="830,236 856,236 852,242 834,242" fill="var(--hull)"/><polygon points="843,218 843,234 856,234" fill="var(--sail)"/></g>
        <circle class="orb a" r="5" fill="#7ef0c4"/><circle class="orb a" r="5" fill="#7ef0c4"/><circle class="orb a" r="5" fill="#7ef0c4"/>
        <text x="230" y="254" text-anchor="middle">lighthouse</text><text x="396" y="232" text-anchor="middle" id="shopName">qwen2.5:14b workshop</text>
        <text x="520" y="112" text-anchor="middle">notebook</text><text x="690" y="280" text-anchor="middle">Claude Code</text><text x="787" y="306" text-anchor="middle">Aider</text><text x="843" y="258" text-anchor="middle">wizard</text>
        </g>
      </svg>
      <div class="story" id="story" aria-live="polite"></div>
    </div>
    <div class="key"><span><b>Boats</b> your coding agents</span><span><b>Lighthouse</b> logs every visit</span><span><b>Workshop</b> the AI model</span><span><b>Glow</b> graphics card at work</span><span><b>Tower</b> the model's notebook (context)</span></div>
  </div>`;
function drawIsland(){const isl=$("island");if(!isl)return;isl.dataset.m=S.mode;
  const pc=Math.min(100,now.ctx),h=Math.round(88*pc/100);const f=$("nbfill");f.setAttribute("height",h);f.setAttribute("y",210-h);f.setAttribute("fill",pc>=85?"#d9483b":"#e3a43a");
  isl.querySelector(".glow").style.opacity=S.mode==="GEN"?(now.gpu/100).toFixed(2):S.mode==="IDLE"?".12":"0";
  $("shopName").textContent=S.model+" workshop";
  $("story").innerHTML=storyLines().map(x=>`<div class="it"><span class="ic" style="background:${x.c}">${x.n}</span><div><p>${H(x.p)}</p><small>${H(x.s)}</small>${x.a?actB(x.a[0],x.a[1]):""}</div></div>`).join("")}
// mount(el): put the markup in its slot, then wire this component's own events.
export function mount(el){el.innerHTML=template;
}
// update(): redraw from shared state. Called by the shell only.
export function update(){drawIsland()}
