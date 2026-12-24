// Renders the PRODUCT dashboard (site/product.html) from docs/ROADMAP.md, the Done cards in docs/KANBAN.md and the GitHub issues labelled goal: G#:
// the Product Goal, the value pillars and how well each is evidenced, the roadmap (Delivered, Now, Next, Later),
// the ordered product backlog (read from GitHub Issues), delivery history from git, and the decision log. The iteration level (one sprint's
// goal, swim lanes and review) is the archive page site/iteration.html (build-board.mjs); current work is the live board,
// site/board.html (GitHub Issues), whose sprint numbers the "Current sprint" strip here reuses. Without a snapshot
// (offline, rate limited) the strip just links to the live board and the page still builds.
// Rules that fail the build: a missing section, an unknown pillar state, a goal marked Delivered while any of its
// cards is not Done, or a Product Goal line left blank. A line may say OPEN, and the page then shows it as open.
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { esc, slug, iso, parseIteration, gitMerges, mergesBetween, tideTable, goalChannels } from "./board-charts.mjs";
import {
  ROOT, SITE_DIR, REPO, STATUSES, WHEN, PILLAR_STATE, inline, parseSections, requireSections, fields, keyValue,
  parseGoals, parseCards, assertArchived, openDebtRows, goalChip, decisionLog, shell, readSources,
} from "./board-data.mjs";
import { typeIcon } from "./board-charts.mjs";
import { snapshot } from "./build-live-board.mjs";
import { sprintBrief, backlogOf, titleHtml } from "./board-view.mjs";
import { COLUMNS, has } from "./board-rules.mjs";

const GOAL_LINES = [["measure", "Measure"], ["target date", "Target date"], ["kill criterion", "Kill criterion"]];

export function parsePillars(section) {
  return section.bullets.map((b) => {
    const [name, rest] = keyValue(b);
    const [state, evidence = ""] = rest.split("|").map((x) => x.trim());
    if (!PILLAR_STATE.includes(state)) throw new Error(`pillar "${name}": state "${state}" must be one of ${PILLAR_STATE.join(", ")}`);
    return { name, state, evidence };
  });
}

// The strip above the numbers: where current work is, with this sprint's counts when a snapshot exists.
export function sprintStrip(snap) {
  if (!snap) return `<div class="panel sprintstrip"><h2>Current sprint</h2><p>Current work moves on the <a class="btn" href="board.html">live board</a>, which reads GitHub Issues. The sprint numbers could not be read when this page was built.</p></div>`;
  const b = sprintBrief(snap);
  const states = COLUMNS.map(([c]) => `<li data-col="${c}"><b>${b.by[c]}</b><span>${c}</span></li>`).join("");
  return `<div class="panel sprintstrip" aria-labelledby="sprint-h">
      <h2 id="sprint-h">${esc(b.title)} <small>current sprint, read from GitHub Issues ${esc(new Date(snap.at).toUTCString())}</small></h2>
      <ul class="sprintstates" aria-label="Stories by state">${states}</ul>
      <p><b>${b.done}<small>/${b.total}</small></b> tasks and tests done across ${b.stories} stor${b.stories === 1 ? "y" : "ies"}. <a class="btn" href="board.html">Open the live board</a></p>
    </div>`;
}

// The delivery chart outlines the current sprint's days, or nothing when there is no sprint to outline.
export function sprintWindow(snap, now) {
  if (!snap) return null;
  const b = sprintBrief(snap);
  if (!b.start) return null;
  return { start: iso(new Date(b.start)), end: b.due ? iso(new Date(b.due)) : iso(now), label: b.title };
}

export function render({ kanban, roadmap, ledger, merges = { dates: null, why: "no history was given" }, now = new Date(), snap = null }) {
  const road = parseSections(roadmap);
  requireSections(road, "docs/ROADMAP.md", ["product goal", "pillars", "not measured yet", "goals", "decisions"]);
  const sections = parseSections(kanban);
  requireSections(sections, "docs/KANBAN.md", ["iteration", "cards"]);
  const goals = parseGoals(road.get("goals"));
  const cards = parseCards(sections.get("cards"), goals);
  const goalText = fields(road.get("product goal"));
  for (const need of ["goal", "vision", "mission", ...GOAL_LINES.map(([k]) => k)]) {
    if (!goalText[need] || !goalText[need].replace(/\|.*$/, "").trim()) throw new Error(`the Product goal section needs a non-empty "${need}" line (write OPEN if it is not decided)`);
  }
  const pillars = parsePillars(road.get("pillars"));
  const iter = fields(sections.get("iteration"));
  parseIteration(iter.dates); // a bad date fails the build, even though the chart now outlines the sprint

  for (const g of goals.filter((x) => x.when === "Delivered")) {
    const mine = cards.filter((c) => c.goal === g.id);
    const open = mine.filter((c) => c.status !== "Done");
    if (!mine.length || open.length) throw new Error(`goal ${g.id} is marked Delivered but ${mine.length ? `${open.map((c) => c.id).join(", ")} is not Done` : "it owns no cards"}`);
  }
  assertArchived(cards); // after the Delivered rule, so that message still comes first

  // Open work comes from GitHub Issues (the one shared selector). An offline build has no backlog and says so.
  const goalOf = (s) => (s.labels || []).map((l) => /^goal: (G\d+)$/.exec(l)?.[1]).find(Boolean) || null;
  const work = snap ? backlogOf(snap) : null;
  // Goal progress counts the archived Done cards plus every issue labelled goal: G# (open or closed).
  const issueCards = snap ? snap.stories.filter((s) => goalOf(s)).map((s) => ({
    id: `#${s.number}`, goal: goalOf(s), status: s.state === "closed" ? "Done" : has(s, "state: active") ? "In progress" : has(s, "ready") ? "Ready" : "Backlog",
  })) : [];
  const allCards = [...cards, ...issueCards];
  const here = cards.filter((c) => c.iter === iter.number);
  const readyCount = work ? work.filter((s) => has(s, "ready")).length : 0;
  const updated = (roadmap.match(/Last updated ([A-Za-z]+ \d{1,2}, \d{4})/) || [])[1] || "";
  const since = iso(new Date(new Date(`${iso(now)}T00:00:00Z`).getTime() - 41 * 86400000));
  const recent = mergesBetween(merges, since, iso(now));
  const delivered = goals.filter((g) => g.when === "Delivered").length;

  const tiles = [
    { value: `${delivered}<small>/${goals.length}</small>`, label: "Goals delivered", note: "every card of the goal is Done" },
    work
      ? { value: String(work.length), label: "Product backlog", note: `${readyCount} Ready, ${work.length - readyCount} not yet` }
      : { value: "n/a", label: "Product backlog", note: "offline build: read from GitHub Issues on the live board" },
    { value: String(openDebtRows(ledger)), label: "Open tech debt", note: `<a href="${REPO}/blob/main/docs/TECH_DEBT.md">rows in the ledger</a>` },
    { value: recent === null ? "n/a" : String(recent), label: "Merged in six weeks", note: recent === null ? "needs the full git history" : "pull requests, measured from git" },
  ].map((t) => `<li class="tile"><b>${t.value}</b><span>${t.label}</span><em>${t.note}</em></li>`).join("\n      ");

  const goalRows = GOAL_LINES.map(([key, label]) => {
    const [value, note = ""] = goalText[key].split("|").map((x) => x.trim());
    const open = /^OPEN$/i.test(value);
    return `<li data-open="${open}"><span class="gl">${label}</span>${open ? `<b class="openchip">OPEN</b>` : `<b>${inline(value)}</b>`}<em>${inline(note)}</em></li>`;
  }).join("\n        ");

  const pillarHtml = pillars.map((p) => `<li class="pillar" data-state="${slug(p.state)}"><div><b>${esc(p.name)}</b><span class="pstate">${p.state}</span></div><p>${inline(p.evidence)}</p></li>`).join("\n        ");

  const columns = WHEN.map((when) => {
    const mine = goals.filter((g) => g.when === when);
    const body = mine.length
      ? `<ul class="goals">\n      ${goalChannels({ goals: mine, cards: allCards, statuses: STATUSES, inline, unread: !snap })}\n      </ul>`
      : `<p class="none">nothing here</p>`;
    return `<div class="rcol" data-when="${slug(when)}"><h3>${when}</h3>${body}</div>`;
  }).join("\n      ");

  // Rows are issue titles, so they go through esc(): a title is text, never markdown or HTML.
  const rows = work ? work.map((s, i) => {
    const goal = goals.find((g) => g.id === goalOf(s));
    const type = has(s, "bug") || s.kind === "bug" ? "Bug" : has(s, "spike") ? "Spike" : "Story";
    const size = ["S", "M", "L"].find((z) => has(s, `size: ${z}`)) || "-";
    const status = s.state === "closed" ? "Done" : has(s, "state: active") ? "In progress" : has(s, "ready") ? "Ready" : "Backlog";
    return `<tr data-type="${type}"><td class="rank">${i + 1}</td><td class="bid">${typeIcon(type)}<span class="cid"><a href="${esc(s.html_url)}">#${s.number}</a></span></td><td>${titleHtml(s.title)}</td><td>${goalChip(goal)}</td><td class="bsz">${size}</td><td><span class="stat" data-status="${slug(status)}">${status}</span></td></tr>`;
  }).join("\n          ") : `<tr><td colspan="6">Offline build: the backlog is read from GitHub Issues, so this build has none. The <a href="board.html">live board</a> has it.</td></tr>`;

  const hereDone = here.filter((c) => c.status === "Done").length;
  const iterCard = `<div class="panel iterbrief" aria-labelledby="iter-h">
      <h2 id="iter-h">Iteration ${esc(iter.number)} <small>${esc(iter.status)} · ${esc(iter.dates)}${iter.status === "Closed" ? " · archive" : ""}</small></h2>
      <p>${inline(iter.goal)}</p>
      <p class="figure"><b>${hereDone}<small>/${here.length}</small></b> cards done</p>
      <a class="btn" href="iteration.html">Open the iteration ${esc(iter.number)} review</a>
    </div>`;

  const main = `  <section class="bhero" aria-label="Introduction">
    <div class="eyebrow"><span><b>●</b> Product level</span>${updated ? `<span>Updated ${esc(updated)}</span>` : ""}<span>Goal, roadmap, backlog</span></div>
    <h1>Product <em>dashboard</em></h1>
    <p class="lede"><b>Goal:</b> ${inline(goalText.goal.split("|")[0].trim())}<br><span class="next">Current work moves on the <a href="board.html">live board</a>. The roadmap below comes from markdown, last edited ${updated ? esc(updated) : "(date unknown)"}. The backlog is read from GitHub Issues.</span></p>
  </section>

  <section aria-label="Product dashboard" id="top">
    ${sprintStrip(snap)}
    <ul class="tiles">
      ${tiles}
    </ul>
    <div class="insights">
      <div class="panel" aria-labelledby="pg-h">
        <h2 id="pg-h">Product goal <small>outcome, number, date, and when we would stop</small></h2>
        <p class="vision"><b>Vision:</b> ${inline(goalText.vision.split("|")[0].trim())}<br><b>Mission:</b> ${inline(goalText.mission.split("|")[0].trim())}</p>
        <ul class="goalspec">
        ${goalRows}
        </ul>
      </div>
      <div class="panel" aria-labelledby="pillars-h">
        <h2 id="pillars-h">Value pillars <small>what we promise, and how well each is evidenced</small></h2>
        <ul class="pillars">
        ${pillarHtml}
        </ul>
      </div>
    </div>
  </section>

  <section class="roadmap" id="roadmap" aria-labelledby="roadmap-h">
    <h2 class="sech" id="roadmap-h">Roadmap <small>each goal is a bet; the bar is one segment per card, filling as cards reach Done. Done cards come from docs/KANBAN.md; issues labelled goal: G# count too.</small></h2>
    <div class="rcols">
      ${columns}
    </div>
  </section>

  <section class="insights below">
    <div class="panel tide-panel" aria-labelledby="tide-h">
      <h2 id="tide-h">Delivery <small>pull requests merged per day, last six weeks</small></h2>
      ${tideTable({ merges, now, iteration: sprintWindow(snap, now) })}
    </div>
    ${iterCard}
  </section>

  <section class="panel backlog-panel" id="backlog" aria-labelledby="backlog-h">
    <h2 id="backlog-h">Ordered product backlog <small>${snap ? `open stories and bugs outside the sprint, read from GitHub Issues ${esc(new Date(snap.at).toUTCString())}` : "offline build: not read from GitHub Issues"}; P0 first, then Ready, then issue number</small></h2>
    <div class="tablewrap"><table class="backlog">
      <thead><tr><th scope="col">#</th><th scope="col">Card</th><th scope="col">What</th><th scope="col">Goal</th><th scope="col">Size</th><th scope="col">Status</th></tr></thead>
      <tbody>
          ${rows}
      </tbody>
    </table></div>
  </section>

  <section class="notes">
    <div class="panel" aria-labelledby="nm-h">
      <h2 id="nm-h">Not measured yet <small>claims we cannot make today</small></h2>
      <ul>
        ${road.get("not measured yet").bullets.map((b) => `<li>${inline(b)}</li>`).join("\n        ")}
      </ul>
    </div>
    <div class="panel" aria-labelledby="decisions-h">
      <h2 id="decisions-h">Decision log</h2>
      <ul class="decisions">
        ${decisionLog(road.get("decisions"))}
      </ul>
    </div>
  </section>

  <p class="boardfoot">Sources: <a href="${REPO}/blob/main/docs/ROADMAP.md">docs/ROADMAP.md</a> (product goal, goals, decisions), <a href="${REPO}/blob/main/docs/KANBAN.md">docs/KANBAN.md</a> (done cards) and <a href="${REPO}/blob/main/docs/TECH_DEBT.md">docs/TECH_DEBT.md</a> (the debt ledger). The backlog is read from GitHub Issues. Rendered here at build time.</p>`;

  return shell({
    title: "Product dashboard",
    description: "Homeport's product dashboard: the product goal, value pillars, roadmap, ordered backlog and delivery history.",
    active: "product.html", skipTo: "top", main,
  });
}

export async function build() {
  const text = readSources({ kanban: "docs/KANBAN.md", roadmap: "docs/ROADMAP.md", ledger: "docs/TECH_DEBT.md" });
  const snap = await snapshot();
  writeFileSync(resolve(SITE_DIR, "product.html"), render({ ...text, merges: gitMerges(ROOT), snap }));
  console.log(`product: rendered site/product.html${snap ? " with the current sprint" : " without sprint numbers"}`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) build();
