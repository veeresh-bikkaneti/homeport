// The Tech view above and beside the board: the progress row, the facts row and the pull requests. Pure.
import { esc, titleHtml, day, link, sizeOf, goalIdOf, placedOf, sprintOf } from "./board-view.mjs";
import { progressOf } from "./board-progress.mjs";
import { COLUMNS } from "./board-rules.mjs";

const SIZES = [["L", "Large"], ["M", "Medium"], ["S", "Small"], ["", "No size"]];
const percent = (n, total) => (total ? Math.round((100 * n) / total) : 0);

const meter = (title, pct, words) => `<section class="box"><h2>${title}</h2><p class="big">${pct}<small>%</small></p><div class="track tall" aria-hidden="true"><i class="fill" style="width:${pct}%"></i></div><p>${words}</p></section>`;

function currentGoal(data) {
  const goal = (data.goals || []).find((g) => g.status === "Now");
  if (!goal) return meter("Current goal", 0, "No goal is marked Now.");
  const mine = progressOf({ all: (data.all || []).filter((i) => goalIdOf(i) === goal.id) });
  return meter(`Current goal: ${goal.id}`, mine.donePct, `${esc(goal.name)}. ${mine.open} open.`);
}

function histogram(open) {
  const types = [...new Set(open.map((i) => i.type))];
  const count = (type, size) => open.filter((i) => i.type === type && sizeOf(i) === size).length;
  const most = Math.max(1, ...types.map((t) => open.filter((i) => i.type === t).length));
  const columns = types.map((type) => `<li><span class="stack" aria-hidden="true">${SIZES.map(([z], i) => { const n = count(type, z); return n ? `<i class="z${i}" style="height:${(100 * n) / most}%"><b>${n}</b></i>` : ""; }).join("")}</span><span>${esc(type)}</span></li>`).join("");
  const words = types.map((type) => `${esc(type)}: ${SIZES.map(([z, name]) => (count(type, z) ? `${count(type, z)} ${name.toLowerCase()}` : "")).filter(Boolean).join(", ")}`).join(". ");
  return `<section class="box histo"><h2>What is left, by type and size</h2>${open.length ? `<ul class="columns-chart">${columns}</ul><ul class="key">${SIZES.map(([, name], i) => `<li><i class="z${i}" aria-hidden="true"></i>${name}</li>`).join("")}</ul><p class="note">${words}.</p>` : "<p>Nothing is left.</p>"}</section>`;
}

export function progressRowHtml(data) {
  const p = progressOf(data);
  return `<div class="release-row">${meter("Whole board", p.donePct, `${p.done} done of ${p.done + p.open} issues`)}${currentGoal(data)}${histogram(p.openList)}</div>`;
}

const fact = (title, value, note) => `<li class="box"><h2>${title}</h2><p class="value">${value}</p><p class="note">${note}</p></li>`;

const merged = (data) => (data.pulls || []).filter((p) => p.merged_at).sort((a, b) => b.merged_at.localeCompare(a.merged_at));

export function factsHtml(data, now = new Date()) {
  const placed = placedOf(data);
  const counts = COLUMNS.map(([c]) => `${placed.filter((p) => p.col === c).length} ${c}`).join(", ");
  const sprint = sprintOf(data, now);
  const inSprint = (data.all || []).filter((i) => sprint && i.milestone === sprint.title);
  const closed = inSprint.filter((i) => i.state === "closed").length;
  const open = (data.pulls || []).filter((p) => p.state === "open");
  const last = merged(data)[0];
  const release = (data.releases || [])[0];
  return `<ul class="facts">
${fact("Board", placed.length, counts)}
${fact(esc(sprint?.title || "Milestone"), sprint ? `${closed} of ${inSprint.length}` : "None", sprint ? `closed${sprint.due_on ? `, due ${esc(day(sprint.due_on))}` : ""}` : "No milestone yet")}
${fact("Open pull requests", open.length || "None", open.length ? "Waiting on review" : last ? `Last merged: PR ${last.number}` : "Nothing merged yet")}
${fact("Latest release", release ? `<a href="${esc(release.url)}">${esc(release.tag)}</a>` : "None", release ? esc(day(release.date)) : "No release read yet")}
</ul>`;
}

export function pullsHtml(data) {
  const open = (data.pulls || []).filter((p) => p.state === "open");
  const row = (p, when, sha) => `<tr><td>${link(p)}</td><td>${titleHtml(p.title)}</td><td>${when}</td><td><code>${esc(sha)}</code></td></tr>`;
  const table = (rows) => `<div class="tablewrap"><table class="backlog"><thead><tr><th scope="col">PR</th><th scope="col">What</th><th scope="col">State</th><th scope="col">Merge commit</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  const done = merged(data).slice(0, 15);
  return `<h2>Open pull requests</h2>${open.length ? table(open.map((p) => row(p, "Open", "-")).join("")) : `<p class="empty">No pull request is open.</p>`}
<h2>Recently merged</h2>${done.length ? table(done.map((p) => row(p, `Merged ${esc(day(p.merged_at))}`, data.shas?.[p.number] || "-")).join("")) : `<p class="empty">No merged pull request was read.</p>`}`;
}
