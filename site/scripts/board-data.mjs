// What the two dashboards share: the agile vocabulary, the markdown parsers, the card face and the page shell.
// The product dashboard (site/product.html) reads docs/ROADMAP.md; the iteration review (site/iteration.html, an archive of
// finished iterations) reads docs/KANBAN.md. Both read the card table in KANBAN.md. The board people work from is the live
// one (site/board.html, from GitHub Issues), which does not use this file. A typo in a lane, status, phase, type, goal or iteration fails the build.
import { readFileSync, existsSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { Marked } from "marked";
import { esc, slug, typeIcon, TYPES } from "./board-charts.mjs";

const here = dirname(fileURLToPath(import.meta.url));
export const ROOT = resolve(here, "../..");
export const SITE_DIR = resolve(here, "..");
export const REPO = "https://github.com/veeresh-bikkaneti/homeport";

// Statuses are the board columns, lanes are the swim lanes (rows), phases are the stages of the delivery cycle.
export const STATUSES = ["Backlog", "Ready", "In progress", "In review", "Testing", "Done"];
export const LANES = [
  { name: "Product", blurb: "What people touch" },
  { name: "Quality", blurb: "Proving it works" },
  { name: "Platform", blurb: "CI, launchers, site, release" },
  { name: "Debt", blurb: "Cleanup and hardening" },
  { name: "Docs", blurb: "What we tell people" },
];
export const PHASES = ["Plan", "Design", "Build", "Test", "Release", "Operate"];
// Where a goal sits on the product roadmap.
export const WHEN = ["Delivered", "Now", "Next", "Later"];
export const ITERATION_STATUS = ["Planned", "Active", "Closed"];
export const PILLAR_STATE = ["Measured", "Tested", "Asserted", "Not measured"];

// Raw HTML typed into the markdown is shown as text, never rendered.
const marked = new Marked({ renderer: { html: (token) => esc(token.text) } });
export const inline = (text) => marked.parseInline(text);

// "## Title" sections of the markdown, each with its bullets and its table rows.
export function parseSections(markdown) {
  const sections = new Map();
  let current = null;
  for (const raw of markdown.replace(/\r\n/g, "\n").split("\n")) {
    const heading = raw.match(/^## (.+)$/);
    if (heading) {
      current = { bullets: [], rows: [], text: [] };
      sections.set(heading[1].trim().toLowerCase(), current);
    } else if (!current) {
      continue;
    } else if (/^- /.test(raw)) {
      current.bullets.push(raw.slice(2).trim());
    } else if (raw.startsWith("|")) {
      current.rows.push(raw.split("|").slice(1, -1).map((c) => c.trim()));
    } else if (raw.trim()) {
      current.text.push(raw.trim());
    }
  }
  return sections;
}

export function requireSections(sections, file, needed) {
  for (const need of needed) {
    if (!sections.has(need)) throw new Error(`${file} is missing the "## ${need}" section`);
  }
}

// "Label: value | note" -> [label, rest]. A bullet with no colon is a typo, so it fails.
export const keyValue = (bullet) => {
  const i = bullet.indexOf(":");
  if (i < 0) throw new Error(`the bullet "${bullet.slice(0, 50)}" needs a "Label: value" colon`);
  return [bullet.slice(0, i).trim(), bullet.slice(i + 1).trim()];
};
export const fields = (section) => Object.fromEntries(section.bullets.map(keyValue).map(([k, v]) => [k.toLowerCase(), v]));

// "- G1: Name | Delivered | what done looks like" -> { id, name, when, note, hue }
export function parseGoals(section) {
  const goals = section.bullets.map((b, i) => {
    const [id, rest] = keyValue(b);
    const [name, when, note = ""] = rest.split("|").map((x) => x.trim());
    if (!/^G\d+$/.test(id)) throw new Error(`goal "${id}" must be named G1, G2, ...`);
    if (!WHEN.includes(when)) throw new Error(`goal ${id}: "${when}" must be one of ${WHEN.join(", ")}`);
    return { id, name, when, note, hue: (i * 53 + 170) % 360 };
  });
  if (new Set(goals.map((g) => g.id)).size !== goals.length) throw new Error("a goal id appears twice");
  return goals;
}

export function parseCards(section, goals = []) {
  const rows = section.rows.filter((r) => !/^-+$/.test(r[0].replace(/:/g, "")) && r[0] !== "ID");
  const seen = new Set();
  return rows.map((r) => {
    const [id, iter, lane, phase, status, size, type, goal, text, proof] = r;
    if (r.length !== 10) throw new Error(`board card ${id || "?"} has ${r.length} cells, expected 10 (a | inside the card text splits a cell: rephrase it)`);
    if (seen.has(id)) throw new Error(`board card id ${id} appears twice`);
    seen.add(id);
    if (iter !== "-" && !/^\d+$/.test(iter)) throw new Error(`card ${id}: Iter must be an iteration number or "-" for the product backlog, got "${iter}"`);
    if (!LANES.some((l) => l.name === lane)) throw new Error(`card ${id}: unknown lane "${lane}"`);
    if (!PHASES.includes(phase)) throw new Error(`card ${id}: unknown phase "${phase}"`);
    if (!STATUSES.includes(status)) throw new Error(`card ${id}: unknown status "${status}"`);
    if (!["S", "M", "L"].includes(size)) throw new Error(`card ${id}: size must be S, M or L, got "${size}"`);
    if (!TYPES.includes(type)) throw new Error(`card ${id}: type must be one of ${TYPES.join(", ")}, got "${type}"`);
    if (goal !== "-" && !goals.some((g) => g.id === goal)) throw new Error(`card ${id}: unknown goal "${goal}"`);
    return { id, iter, lane, phase, status, size, type, goal, text, proof };
  });
}

// docs/KANBAN.md is the iteration 1 archive, so it holds only Done cards. Open work lives in GitHub Issues.
export function assertArchived(cards) {
  const open = cards.filter((c) => c.status !== "Done");
  if (open.length) throw new Error(`docs/KANBAN.md is the iteration 1 archive and holds only Done cards; move ${open.map((c) => c.id).join(", ")} to GitHub Issues (the live board) with the manifest`);
}

// Open rows in the ledger table: a row whose "Fixes in" cell starts with "open".
export function openDebtRows(ledger) {
  return ledger.replace(/\r\n/g, "\n").split("\n")
    .filter((line) => line.startsWith("|"))
    .filter((line) => /^\s*open/i.test(line.split("|").slice(1, -1)[3] || "")).length;
}

// The Jira-style card face: type icon, colored left edge, goal label, effort badge.
export const goalChip = (goal) => goal ? `<span class="gchip" style="--gh:${goal.hue}" title="Goal ${esc(goal.id)}: ${esc(goal.name)}">${esc(goal.name)}</span>` : "";
export const cardHtml = (goals) => (c) => {
  const goal = goals.find((g) => g.id === c.goal);
  return `<li class="cardlet" data-size="${c.size}" data-type="${c.type}" id="card-${slug(c.id)}">
            <div class="cardtop">${typeIcon(c.type)}<span class="cid">${esc(c.id)}</span><span class="phase" data-phase="${c.phase}">${c.phase}</span><span class="sz" title="Relative effort for one focused pull request">${c.size}</span></div>
            <p>${inline(c.text)}</p>
            <div class="cardfoot">${goalChip(goal)}${c.proof && c.proof !== "none yet" ? `<small class="proof">${inline(c.proof)}</small>` : ""}</div>
          </li>`;
};

const NAV = [
  ["index.html#guide", "Guide"], ["index.html#coding-apps", "Coding apps"], ["index.html#watch", "Watch"],
  ["game/", "Game"], ["docs/", "Docs"], ["product.html", "Product"], ["board.html", "Board"], ["index.html#limits", "Limits"],
];

// One page shell for both dashboards, so the header, nav and fonts cannot drift apart.
export function shell({ title, description, active, skipTo, main }) {
  const nav = NAV.map(([href, label]) => `<a href="${href}"${href === active ? ' class="on" aria-current="page"' : ""}>${label}</a>`).join("");
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${esc(title)} | Homeport</title>
  <meta name="description" content="${esc(description)}">
  <meta name="color-scheme" content="dark">
  <meta name="theme-color" content="#02040a">
  <link rel="icon" href="brand/homeport-mark.svg" type="image/svg+xml">
</head>
<body class="board-page">
  <a class="skip" href="#${skipTo}">Skip to the content</a>
<header><div class="wrap">
  <a class="mark" href="index.html"><img class="logo" src="brand/homeport-mark.svg" alt="" width="26" height="26">Homeport</a>
  <nav aria-label="Page sections">${nav}</nav>
  <a class="gh" href="${REPO}">GitHub</a><details class="menu"><summary>Menu</summary><div>${nav}<a href="${REPO}">GitHub</a></div></details>
</div></header>

  <main class="wrap">
${main}
  </main>
  <script type="module" src="src/board.js"></script>
</body>
</html>
`;
}

export function readSources(files) {
  const text = {};
  for (const [key, rel] of Object.entries(files)) {
    const file = resolve(ROOT, rel);
    if (!existsSync(file)) throw new Error(`${rel} not found; run the build from the repo checkout`);
    text[key] = readFileSync(file, "utf8");
  }
  return text;
}

// Decisions: "- Dec 10, 2026: what | why | revisit when"
export function decisionLog(section) {
  return section.bullets.map(keyValue).map(([date, rest]) => {
    const [what, why = "", revisit = ""] = rest.split("|").map((x) => x.trim());
    return `<li><b>${esc(date)}</b> ${inline(what)}${why ? `<br><span>Why: ${inline(why)}</span>` : ""}${revisit ? `<br><span>Revisit: ${inline(revisit)}</span>` : ""}</li>`;
  }).join("\n        ");
}
