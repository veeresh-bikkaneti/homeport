// Renders the iteration REVIEW page (site/iteration.html) from docs/KANBAN.md: one finished iteration's goal, swim lanes,
// statuses, delivery phases and its review. It is an archive; the board people work from is the live one, board.html. The product level (goals, roadmap, backlog) is site/product.html, built from
// docs/ROADMAP.md by build-product.mjs. Edit a card's Status cell on GitHub and the board follows at the next build.
// A missing file or section, an unknown lane, status, phase, type, goal or iteration, or a duplicate card id fails
// the build, so a typo cannot silently drop a card. Writes site/iteration.html (git-ignored); vite picks it up as an input.
// The live board (site/board.html) reads GitHub Issues and is the only current board: see build-live-board.mjs.
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { esc, slug, parseIteration, gitMerges, mergesBetween, goalChannels } from "./board-charts.mjs";
import {
  ROOT, SITE_DIR, REPO, STATUSES, LANES, PHASES, ITERATION_STATUS, inline, parseSections, requireSections, fields,
  keyValue, parseGoals, parseCards, assertArchived, cardHtml, shell, readSources,
} from "./board-data.mjs";

// Kept as exports so the tests and the product page can import everything from one place.
export { STATUSES, LANES, PHASES, parseSections, parseGoals, parseCards, openDebtRows } from "./board-data.mjs";

export function render({ kanban, roadmap, merges = { dates: null, why: "no history was given" }, now = new Date() }) {
  const sections = parseSections(kanban);
  requireSections(sections, "docs/KANBAN.md", ["iteration", "metrics", "definition of done", "review", "cards", "testing"]);
  const road = parseSections(roadmap);
  requireSections(road, "docs/ROADMAP.md", ["goals"]);
  const goals = parseGoals(road.get("goals"));
  const everyCard = parseCards(sections.get("cards"), goals);
  assertArchived(everyCard);

  const iter = fields(sections.get("iteration"));
  for (const need of ["number", "status", "dates", "goal"]) {
    if (!iter[need]) throw new Error(`the Iteration section needs a "${need[0].toUpperCase() + need.slice(1)}:" line`);
  }
  if (!ITERATION_STATUS.includes(iter.status)) throw new Error(`Iteration status "${iter.status}" must be one of ${ITERATION_STATUS.join(", ")}`);
  const iteration = parseIteration(iter.dates);
  const cards = everyCard.filter((c) => c.iter === iter.number);
  const backlog = everyCard.filter((c) => c.iter === "-");
  const updated = (kanban.match(/Last updated ([A-Za-z]+ \d{1,2}, \d{4})/) || [])[1] || "";
  const count = (status) => cards.filter((c) => c.status === status).length;
  const merged = mergesBetween(merges, iteration.start, iteration.end);

  const tiles = [
    { value: `${count("Done")}<small>/${cards.length}</small>`, label: "Cards done", note: `of the ${cards.length} cards in iteration ${esc(iter.number)}` },
    { value: String(count("In progress")), label: "In progress", note: "work in progress right now" },
    { value: String(count("In review") + count("Testing")), label: "In review or testing", note: "waiting on a verdict" },
    { value: merged === null ? "n/a" : String(merged), label: "Merged this iteration", note: merged === null ? "needs the full git history" : "pull requests, measured from git" },
    ...sections.get("metrics").bullets.map((b) => {
      const [label, rest] = keyValue(b);
      const [value, note = ""] = rest.split("|").map((x) => x.trim());
      return { value: esc(value), label: esc(label), note: inline(note) };
    }),
  ].map((t) => `<li class="tile"><b>${t.value}</b><span>${t.label}</span><em>${t.note}</em></li>`).join("\n      ");

  const phases = PHASES.map((p) => {
    const inPhase = cards.filter((c) => c.phase === p);
    const finished = inPhase.filter((c) => c.status === "Done").length;
    return `<li data-phase="${p}"${inPhase.length > finished ? ' class="active"' : ""}><span>${p}</span><b>${finished}<small>/${inPhase.length}</small></b><em>done</em></li>`;
  }).join("\n      ");

  // A finished iteration shows only the columns its cards ended in, so no lane is a row of "nothing here".
  const closed = iter.status === "Closed";
  const shown = closed && cards.length ? STATUSES.filter((s) => count(s)) : STATUSES;
  const head = shown.map((s) => `<span data-status="${slug(s)}">${s}<b>${count(s)}</b></span>`).join("");
  const lanes = LANES.map((lane) => {
    const mine = cards.filter((c) => c.lane === lane.name);
    const wip = mine.filter((c) => c.status === "In progress").length;
    const cells = shown.map((status) => {
      const here = mine.filter((c) => c.status === status);
      return `<div class="cell${here.length ? "" : " empty"}" data-status="${slug(status)}"><h4>${status}</h4>${here.length ? `<ul class="cards">\n          ${here.map(cardHtml(goals)).join("\n          ")}\n        </ul>` : `<p class="none">nothing here</p>`}</div>`;
    }).join("\n        ");
    return `    <section class="lane" data-lane="${slug(lane.name)}" aria-labelledby="lane-${slug(lane.name)}">
      <div class="lanelabel"><h3 id="lane-${slug(lane.name)}">${lane.name}</h3><p>${lane.blurb}</p><span class="wip">${mine.length} ${mine.length === 1 ? "card" : "cards"} · ${wip} in progress</span></div>
      <div class="cells">
        ${cells}
      </div>
    </section>`;
  }).join("\n");

  const touched = goals.filter((g) => cards.some((c) => c.goal === g.id));
  const review = sections.get("review").bullets.map(keyValue).map(([kind, text]) => `<li data-kind="${slug(kind)}"><b>${esc(kind)}</b> ${inline(text)}</li>`).join("\n        ");
  const ready = backlog.filter((c) => c.status === "Ready").slice(0, 6);
  const planning = ready.length
    ? `<ol class="candidates">${ready.map((c) => `<li><span class="cid">${esc(c.id)}</span> ${inline(((c.text.match(/\*\*(.+?)\*\*/) || [, c.text])[1]).replace(/\.$/, ""))}</li>`).join("")}</ol>`
    : `<p class="none">Nothing is marked Ready at the top of the product backlog yet.</p>`;

  const main = `  <section class="bhero" aria-label="Introduction">
    <div class="eyebrow"><span><b>●</b> Iteration ${esc(iter.number)} · ${esc(iter.status)}</span><span>${esc(iter.dates)}</span>${updated ? `<span>Updated ${esc(updated)}</span>` : ""}</div>
    <h1>Iteration ${esc(iter.number)} <em>${closed ? "review" : "board"}</em></h1>
    <p class="lede"><b>Iteration goal:</b> ${inline(iter.goal)}<br><span class="next">For the product goal, roadmap and backlog, see the <a href="product.html">product dashboard</a>.</span></p>
  </section>
  <aside class="archive" aria-label="${closed ? "Archive notice" : "Where the live board is"}">
    <p>${closed ? `<b>This is an archive.</b> Iteration ${esc(iter.number)} is closed and these cards will not change. Current work is on the <a href="board.html">live board</a>, which reads GitHub Issues.` : `The <a href="board.html">live board</a> reads GitHub Issues and is where current work moves.`}</p>
  </aside>

  <section aria-label="Iteration dashboard">
    <ul class="tiles">
      ${tiles}
    </ul>
    <div class="panel" aria-labelledby="goals-h">
      <h2 id="goals-h">Goals this iteration worked on <small>counting only iteration ${esc(iter.number)}'s cards, one segment per card</small></h2>
      <ul class="goals cols">
      ${goalChannels({ goals: touched, cards, statuses: STATUSES, inline })}
      </ul>
    </div>
    <ol class="phases" aria-label="Delivery phases, cards done of cards in the phase">
      ${phases}
    </ol>
  </section>

  <section class="boardwrap" id="board" style="--cols:${shown.length}" aria-labelledby="board-h">
    <h2 class="sr" id="board-h">Swim lane board</h2>
    <div class="lanehead" aria-hidden="true"><span class="corner">Lane</span>${head}</div>
${lanes}
  </section>

  <section class="notes">
    <div class="panel" aria-labelledby="review-h">
      <h2 id="review-h">${closed ? "Iteration review" : "Iteration review (so far)"}</h2>
      <ul class="review">
        ${review}
      </ul>
    </div>
    <div class="panel" aria-labelledby="plan-h">
      <h2 id="plan-h">Next iteration <small>${closed ? "not planned yet" : "planning"}</small></h2>
      ${closed
        ? `<p>Pick the next work from the live <a href="product.html#backlog">product backlog</a>.</p>`
        : `<p>Scope and capacity are the owner's call. The Ready cards at the top of the <a href="product.html#backlog">product backlog</a> are the candidates:</p>${planning}`}
    </div>
    <div class="panel" aria-labelledby="dod-h">
      <h2 id="dod-h">Definition of done</h2>
      <ul>
        ${sections.get("definition of done").bullets.map((b) => `<li>${inline(b)}</li>`).join("\n        ")}
      </ul>
    </div>
    <div class="panel" aria-labelledby="testing-h">
      <h2 id="testing-h">Testing</h2>
      <ul>
        ${sections.get("testing").bullets.map((b) => `<li>${inline(b)}</li>`).join("\n        ")}
      </ul>
    </div>
  </section>

  <p class="boardfoot">Edited as markdown: <a href="${REPO}/blob/main/docs/KANBAN.md">docs/KANBAN.md</a> (this iteration's cards). Product level: <a href="${REPO}/blob/main/docs/ROADMAP.md">docs/ROADMAP.md</a>. Rendered here at build time.</p>`;

  return shell({
    title: `Iteration ${iter.number} ${closed ? "review (archive)" : "board"}`,
    description: "Homeport's iteration review: one iteration's goal, swim lanes, statuses and delivery phases, rendered from the repo's markdown. Archived once the iteration closes.",
    active: "iteration.html", skipTo: "board", main,
  });
}

export function build() {
  const text = readSources({ kanban: "docs/KANBAN.md", roadmap: "docs/ROADMAP.md" });
  writeFileSync(resolve(SITE_DIR, "iteration.html"), render({ ...text, merges: gitMerges(ROOT) }));
  console.log("board: rendered site/iteration.html");
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) build();
