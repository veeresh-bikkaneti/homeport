// The Product view: how Homeport is going, in plain words. Pure: data in, markup out, every GitHub value escaped.
// data.goals comes from docs/ROADMAP.md at build time; data.releases and data.all come from GitHub.
import { esc, titleHtml, day, finishedOf, goalIdOf, sprintOf } from "./board-view.mjs";
import { progressOf } from "./board-progress.mjs";
import { has, laneOf } from "./board-rules.mjs";

const MILESTONES = [80, 90];
const RADIUS = 80;
const STAGES = ["Now", "Next", "Later"];

export function parseGoals(markdown) {
  return [...markdown.matchAll(/^- (G\d+): (.+?) \| (Delivered|Now|Next|Later) \| (.+?)\s*$/gm)].map(([, id, name, status, text]) => ({ id, name, status, text }));
}

const openOf = (data) => progressOf(data).openList;
const goalsOf = (data, status) => (data.goals || []).filter((g) => g.status === status);
const openIn = (data, goals) => openOf(data).filter((i) => goals.some((g) => g.id === goalIdOf(i)));

export function slicesOf(data) {
  const p = progressOf(data);
  const stages = STAGES.map((label) => ({ label, n: openIn(data, goalsOf(data, label)).length }));
  const none = p.open - stages.reduce((n, s) => n + s.n, 0);
  return [{ label: "Done", n: p.done }, ...stages, { label: "No goal yet", n: none }];
}

export function meterHtml(data, now = new Date()) {
  const p = progressOf(data), total = p.done + p.open;
  const sprint = sprintOf(data, now);
  const idle = sprint && p.open && !(data.all || []).some((i) => i.state === "open" && i.milestone === sprint.title);
  return `<section class="box meter" aria-label="Tickets delivered">
<p class="big">${p.donePct}<small>%</small></p><p class="of">of tickets delivered</p>
<div class="track tall" aria-hidden="true"><i class="fill" style="width:${p.donePct}%"></i></div>
<p>${p.done} of ${total} tickets are done and ${p.open} are left.${idle ? ` ${esc(sprint.title)} is finished, so all ${p.open} wait in the backlog.` : ""}</p>
<p class="note">Tickets are not features.</p></section>`;
}

// A point on the ring, `share` percent clockwise from the top.
const at = (share, radius) => {
  const angle = (share / 100) * 2 * Math.PI;
  return [(Math.sin(angle) * radius).toFixed(1), (-Math.cos(angle) * radius).toFixed(1)];
};

function rings(slices, total) {
  let start = 0;
  return slices.map((s, i) => {
    const share = total ? (s.n / total) * 100 : 0;
    const ring = `<circle class="slice s${i}" r="${RADIUS}" pathLength="100" stroke-dasharray="${share} ${100 - share}" stroke-dashoffset="${-start}" transform="rotate(-90)"/>`;
    start += share;
    return ring;
  }).join("");
}

function ticks(passed) {
  return MILESTONES.map((mark) => {
    const [x1, y1] = at(mark, RADIUS - 14), [x2, y2] = at(mark, RADIUS + 20), [x, y] = at(mark, RADIUS + 28);
    return `<line class="tick" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/><circle class="dot${passed(mark) ? " passed" : ""}" cx="${x2}" cy="${y2}" r="4"/><text class="ms" x="${x}" y="${y}" text-anchor="end">${mark}%</text>`;
  }).join("");
}

export function donutHtml(data) {
  const p = progressOf(data), total = p.done + p.open, slices = slicesOf(data);
  const passed = (mark) => total > 0 && p.done * 100 >= mark * total;
  const now = goalsOf(data, "Now").map((g) => `${g.id} ${g.name}`).join(", ");
  const nowLine = now ? `Now: ${now}` : "No goal is marked Now";
  const spoken = [`${p.donePct}% done`, ...slices.map((s) => `${s.label} ${s.n}`), ...MILESTONES.map((m) => `${m}% milestone ${passed(m) ? "passed" : "not passed"}`), nowLine].join(", ");
  return `<section class="box donut" aria-label="Product status">
<svg viewBox="-140 -112 252 220" role="img" aria-label="${esc(spoken)}">${rings(slices, total)}${ticks(passed)}<text class="figure" text-anchor="middle" y="6">${p.donePct}%</text><text class="done" text-anchor="middle" y="28">done</text></svg>
<ul class="key">${slices.map((s, i) => `<li><i class="s${i}" aria-hidden="true"></i>${s.label} <b>${s.n}</b></li>`).join("")}</ul>
<p>${esc(nowLine)}</p></section>`;
}

function goalTiles(data) {
  const open = openOf(data);
  const tiles = (data.goals || []).map((g) => {
    const state = g.status === "Delivered" ? "Delivered" : `${g.status}: ${open.filter((i) => goalIdOf(i) === g.id).length} open`;
    return `<li class="pgoal ${g.status.toLowerCase()}"><b>${g.id}</b><span>${esc(g.name)}</span><em>${state}</em></li>`;
  }).join("");
  const adrift = open.filter((i) => !goalIdOf(i) || laneOf(i) === "Unplanned").filter((i) => !has(i, "task") && !has(i, "test"));
  const line = adrift.length ? `<p class="note">No goal or lane yet: ${adrift.map((i) => `<a href="${esc(i.html_url)}">${titleHtml(i.title)}</a>`).join("; ")}.</p>` : "";
  return `<h2>Product goals, in order</h2><ol class="pgoals">${tiles}</ol>${line}`;
}

const works = (data) => `<h2>Works today</h2><ul class="grid">${goalsOf(data, "Delivered").map((g) => `<li class="box"><h3>${esc(g.name)}</h3><p>${titleHtml(g.text)}</p></li>`).join("")}</ul>`;

export function releaseKind(r) {
  const [, minor, patch] = /(\d+)\.(\d+)\.(\d+)/.exec(r.tag)?.slice(1).map(Number) || [];
  if (r.prerelease) return "Pre-release";
  if (patch) return "Patch release";
  return minor ? "Minor release" : "Major release";
}

function releases(data) {
  const list = [...(data.releases || [])].sort((a, b) => String(b.date).localeCompare(String(a.date)));
  if (!list.length) return "";
  return `<h2>Milestones reached</h2><ul class="grid releases">${list.map((r) => `<li class="box"><p class="kind">${releaseKind(r)}</p><h3><a href="${esc(r.url)}">${esc(r.tag)}</a></h3><p>${esc(day(r.date))}</p></li>`).join("")}</ul>`;
}

const titles = (items) => (items.length ? `<ul>${items.map((i) => `<li>${titleHtml(i.title)}</li>`).join("")}</ul>` : `<p class="note">Nothing open here.</p>`);

function next(data) {
  const block = (status) => goalsOf(data, status).map((g) => `<h3>${status}: ${esc(g.name)}</h3>${titles(openIn(data, [g]))}`).join("");
  return `<section class="box"><h2>What’s next</h2>${block("Now")}${block("Next")}</section>`;
}

function stillOpen(data) {
  const rows = slicesOf(data).slice(1), most = Math.max(1, ...rows.map((r) => r.n));
  return `<section class="box"><h2>What is still open</h2><ul class="bars">${rows.map((r) => `<li><span>${r.label}</span><span class="track" aria-hidden="true"><i class="fill" style="width:${(100 * r.n) / most}%"></i></span><span class="num">${r.n}</span></li>`).join("")}</ul></section>`;
}

function justFinished(data) {
  const five = finishedOf(data).filter((i) => i.closed_at).slice(0, 5);
  if (!five.length) return "";
  return `<h2>Just finished</h2><ul class="finished box">${five.map((i) => `<li><span>${titleHtml(i.title)}</span><time datetime="${esc(i.closed_at)}">${esc(day(i.closed_at))}</time></li>`).join("")}</ul>`;
}

export function productHtml(data, now = new Date()) {
  return `<div class="release-row">${meterHtml(data, now)}${donutHtml(data)}</div>
${goalTiles(data)}
${works(data)}
${releases(data)}
<div class="pair">${next(data)}${stillOpen(data)}</div>
${justFinished(data)}`;
}
