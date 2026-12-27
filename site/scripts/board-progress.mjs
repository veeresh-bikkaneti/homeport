// How much is delivered and how much is left, by type and by lane. Pure and browser-safe, like board-view.mjs.
// Delivered = closed as completed; outstanding = open; closed for any other reason counts in neither.
import { esc, titleHtml } from "./board-view.mjs";

const TYPES = ["bug", "story", "task", "enhancement"]; // first label that matches wins
const LANES = ["Product", "Quality", "Debt", "Platform", "Docs", "No lane"];
const cap = (s) => s[0].toUpperCase() + s.slice(1);
const labelled = (i, prefix) => i.labels.find((l) => l.startsWith(prefix))?.slice(prefix.length) || "";
const typeName = (i) => cap(TYPES.find((t) => i.labels.includes(t)) || "unlabelled");
const laneName = (i) => labelled(i, "lane: ") || "No lane";
const delivered = (i) => i.state === "closed" && (!i.state_reason || i.state_reason === "completed");
const pct = (n, total) => (total ? Math.round((100 * n) / total) : 0);

function groups(items, names, nameOf) {
  const all = [...names, ...new Set(items.map(nameOf).filter((n) => !names.includes(n)))];
  return all.map((name) => {
    const mine = items.filter((i) => nameOf(i) === name);
    const done = mine.filter(delivered).length;
    return { name, done, open: mine.length - done, items: mine };
  }).filter((r) => r.items.length);
}

export function progressOf(data) {
  const all = data.all || [];
  const items = all.filter((i) => i.state === "open" || delivered(i)).sort((a, b) => a.number - b.number);
  const openList = items.filter((i) => i.state === "open").map((i) => ({ ...i, type: typeName(i), lane: laneName(i), size: labelled(i, "size: ") }));
  const done = items.length - openList.length;
  const donePct = pct(done, items.length);
  return {
    done, open: openList.length, dropped: all.length - items.length, donePct, openPct: items.length ? 100 - donePct : 0,
    byType: groups(items, TYPES.concat("unlabelled").map(cap), typeName),
    byLane: groups(items, LANES, laneName),
    openList,
  };
}

const hue = (name) => `pg-${name.toLowerCase().replace(/[^a-z]+/g, "-")}`;
const link = (i) => `<a href="${esc(i.html_url)}">#${esc(i.number)}</a>`;

// A donut is one circle per slice, each drawn as a dash of its share of a 100-long ring.
function donut(title, slices) {
  const total = slices.reduce((n, s) => n + s.n, 0);
  let at = 25;
  const rings = slices.filter((s) => s.n).map((s) => {
    const share = (100 * s.n) / total;
    const ring = `<circle class="${s.cls}" r="15.915" cx="21" cy="21" pathLength="100" stroke-dasharray="${share} ${100 - share}" stroke-dashoffset="${at}"/>`;
    at -= share;
    return ring;
  }).join("");
  const text = slices.map((s) => `${s.name} ${pct(s.n, total)}% (${s.n})`).join(", ");
  return `<figure class="panel"><figcaption>${title}</figcaption><svg viewBox="0 0 42 42" role="img" aria-label="${esc(`${title}: ${text || "none"}`)}">${rings}</svg>
<ul>${slices.map((s) => `<li><i class="${s.cls}"></i>${esc(s.name)} <b>${pct(s.n, total)}%</b> (${s.n})</li>`).join("") || "<li>Nothing open</li>"}</ul></figure>`;
}

function bars(title, rows) {
  const most = Math.max(1, ...rows.map((r) => r.done + r.open));
  return `<h2>${title}</h2>${rows.map((r) => `<div class="pg-row ${hue(r.name)}"><span>${esc(r.name)}</span><div class="pg-stack" role="img" aria-label="${esc(`${r.name}: ${r.done} done, ${r.open} left`)}"><i class="done" style="width:${(100 * r.done) / most}%"></i><i class="left" style="width:${(100 * r.open) / most}%"></i></div><span>${r.done} done, ${r.open} left</span></div>`).join("")}`;
}

export function progressHtml(data) {
  const p = progressOf(data);
  const total = p.done + p.open;
  if (!total) return `<div class="progress"><p class="note">No tickets to count yet. Press Refresh to read GitHub.</p></div>`;
  const most = [...p.byType].sort((a, b) => b.open - a.open)[0];
  const lead = `${p.donePct}% of the planned tickets are closed. ${p.open ? `${p.open} ${p.open === 1 ? "is" : "are"} still open, and the type with the most left is ${most.name}, with ${most.open} open.` : "None are open."}`;
  return `<div class="progress">
<p class="pg-lead">${esc(lead)}</p>
<div class="pg-big"><p><b>${p.donePct}%</b> delivered (${p.done})</p><p><b>${p.openPct}%</b> outstanding (${p.open})</p></div>
<div class="pg-wide" role="img" aria-label="${p.donePct}% delivered, ${p.openPct}% outstanding"><i style="width:${p.donePct}%"></i></div>
<div class="pg-donuts">${donut("Delivered vs outstanding", [{ name: "Delivered", n: p.done, cls: "pg-done" }, { name: "Outstanding", n: p.open, cls: "pg-open" }])}${donut("Open work by type", p.byType.filter((r) => r.open).map((r) => ({ name: r.name, n: r.open, cls: hue(r.name) })))}</div>
<h2>One square per ticket</h2>
<p class="note">Filled is closed, hollow is open.</p>
${p.byType.map((r) => `<div class="pg-grid ${hue(r.name)}"><span>${esc(r.name)}</span><div>${r.items.map((i) => { const tip = esc(`#${i.number} ${i.title}`); return `<a class="${i.state === "open" ? "left" : "done"}" href="${esc(i.html_url)}" title="${tip}" aria-label="${tip}, ${i.state === "open" ? "open" : "closed"}"></a>`; }).join("")}</div></div>`).join("")}
${bars("Done and left, by type", p.byType)}
${bars("Done and left, by lane", p.byLane)}
<h2>Open tickets</h2>
<table class="backlog"><thead><tr><th>Issue</th><th>Title</th><th>Type</th><th>Lane</th><th>Size</th></tr></thead><tbody>${p.openList.map((i) => `<tr><td>${link(i)}</td><td>${titleHtml(i.title)}</td><td>${esc(i.type)}</td><td>${esc(i.lane)}</td><td>${esc(i.size) || "-"}</td></tr>`).join("")}</tbody></table>
<details><summary>How these numbers are counted</summary>
<ul><li>These are GitHub issues, read live. Pull requests are not counted.</li>
<li>Delivered means closed as completed. Outstanding means open. Closed as not planned or duplicate is left out of both (${p.dropped} now).</li>
<li>Every ticket counts the same. Size labels exist only on open tickets, so a size-weighted percent can't be worked out.</li>
<li>This counts tickets, not working capabilities: the 38-row capability scorecard has not run.</li></ul></details>
</div>`;
}
