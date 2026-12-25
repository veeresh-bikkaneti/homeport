// The dashboard pieces of the scrum board page, kept apart from the markdown parsing in build-board.mjs:
// goal channels (progress) and the tide table (delivery, from git history).
// Every function takes plain data and returns an HTML string, so tests can feed it fixtures.
import { execFileSync } from "node:child_process";

export const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
export const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const iso = (d) => d.toISOString().slice(0, 10);
const pretty = (isoDay) => `${MONTHS[Number(isoDay.slice(5, 7)) - 1]} ${Number(isoDay.slice(8, 10))}`;
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// "Dec 9 to Dec 10, 2026" or "Dec 28 to Jan 3, 2027" -> { start: "2026-12-28", end: "2027-01-03" }
export function parseIteration(text) {
  const m = /^([A-Za-z]{3})[a-z]* (\d{1,2}) to (?:([A-Za-z]{3})[a-z]* )?(\d{1,2}), (\d{4})/.exec(text || "");
  const month = (name) => MONTHS.findIndex((x) => x.toLowerCase() === (name || "").toLowerCase());
  if (!m || month(m[1]) < 0 || (m[3] && month(m[3]) < 0)) {
    throw new Error(`the Iteration "Dates" line must read like "Dec 9 to Dec 10, 2026", got "${text || ""}"`);
  }
  const year = Number(m[5]);
  const endMonth = m[3] ? month(m[3]) : month(m[1]);
  const startYear = month(m[1]) > endMonth ? year - 1 : year;
  const day = (y, mo, d) => iso(new Date(Date.UTC(y, mo, d)));
  return { start: day(startYear, month(m[1]), Number(m[2])), end: day(year, endMonth, Number(m[4])) };
}

// Dates (YYYY-MM-DD) of the pull requests merged along this checkout's first-parent history.
// A shallow clone cannot tell the story, so it says so instead of drawing a lie.
export function gitMerges(cwd) {
  try {
    const git = (...args) => execFileSync("git", args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
    if (git("rev-parse", "--is-shallow-repository").trim() === "true") return { dates: null, why: "this checkout is shallow" };
    // A merge is either a merge commit ("Merge pull request #N") or a squash commit that ends "(#N)". Each PR counts once.
    const seen = new Set();
    const dates = [];
    for (const line of git("log", "--first-parent", "--format=%cs%x09%s", "HEAD").split("\n")) {
      const [day, subject = ""] = line.split("\t");
      const m = /^Merge pull request #(\d+)\b/.exec(subject) || /\(#(\d+)\)\s*$/.exec(subject);
      if (!m || seen.has(m[1])) continue;
      seen.add(m[1]);
      dates.push(day);
    }
    return { dates };
  } catch {
    return { dates: null, why: "git history is not available here" };
  }
}

// How many merged pull requests fall between two dates (inclusive), or null when history is missing.
export function mergesBetween(merges, start, end) {
  return merges && merges.dates ? merges.dates.filter((d) => d >= start && d <= end).length : null;
}

// Delivery: one bar per day for the last six weeks, merged pull requests only (real dates, nothing invented).
// iteration is { start, end, label } to outline one window of days, or null for no outline.
export function tideTable({ merges, now, iteration = null, days = 42 }) {
  if (!merges || !merges.dates) {
    return `<p class="tide-none">The delivery chart needs the full git history (${esc((merges && merges.why) || "unavailable")}). The deployed site builds from a full clone.</p>`;
  }
  const last = new Date(`${iso(now)}T00:00:00Z`);
  const span = [];
  for (let i = days - 1; i >= 0; i--) span.push(iso(new Date(last.getTime() - i * 86400000)));
  const counts = new Map(span.map((d) => [d, 0]));
  for (const d of merges.dates) if (counts.has(d)) counts.set(d, counts.get(d) + 1);
  const total = [...counts.values()].reduce((a, b) => a + b, 0);
  const peak = Math.max(1, ...counts.values());
  const peakDay = [...counts].find(([, n]) => n === peak && n > 0);
  const inWindow = (d) => iteration && d >= iteration.start && d <= iteration.end;
  const label = iteration?.label || "this iteration";
  const inIteration = span.filter(inWindow).reduce((a, d) => a + counts.get(d), 0);
  const avg = total / days;
  const bars = span.map((d) => {
    const n = counts.get(d);
    const monday = new Date(`${d}T00:00:00Z`).getUTCDay() === 1;
    const flag = inWindow(d) ? ' data-iter="1"' : "";
    return `<li class="day"${flag} data-n="${n}" style="--h:${(n / peak).toFixed(3)}" title="${pretty(d)}: ${plural(n, "pull request")} merged">${monday ? `<b>${pretty(d)}</b>` : ""}</li>`;
  }).join("");
  const summary = `${plural(total, "pull request")} merged in ${days / 7} weeks`
    + (peakDay ? `, busiest day ${peak} on ${pretty(peakDay[0])}` : "") + (iteration ? `, ${inIteration} in ${label}` : "");
  return `<figure class="tide" aria-label="${esc(summary)}">
        <div class="tide-plot" style="--avg:${(avg / peak).toFixed(3)}"><ol>${bars}</ol><span class="mean" title="Average per day over the window">avg ${avg.toFixed(1)}/day</span></div>
        <figcaption>${esc(summary)}. ${iteration ? `The outlined bars are ${esc(label)}. ` : ""}Source: <code>git log</code>, one count per pull request.</figcaption>
      </figure>`;
}

// Progress: one channel per goal, one segment per card, filled by status. A goal with every card Done is docked.
// unread: the build had no GitHub read, so only the archived Done cards are counted and no goal may read as docked.
export function goalChannels({ goals, cards, statuses, inline, unread = false }) {
  const rank = (s) => statuses.indexOf(s);
  return goals.map((g) => {
    const mine = cards.filter((c) => c.goal === g.id).sort((a, b) => rank(b.status) - rank(a.status) || a.id.localeCompare(b.id));
    const done = mine.filter((c) => c.status === "Done").length;
    const started = mine.some((c) => c.status !== "Backlog" && c.status !== "Ready");
    // A Delivered goal stays docked when someone files more work on it; the note says how much is open.
    const extra = g.when === "Delivered" ? mine.length - done : 0;
    const state = mine.length && (done === mine.length || extra) ? "docked" : started || done ? "under-way" : "moored";
    const label = unread && g.when !== "Delivered" ? "Issues not read" : { docked: "Docked", "under-way": "Under way", moored: "Moored" }[state];
    const segs = mine.length
      ? mine.map((c) => `<li data-status="${slug(c.status)}" title="${esc(c.id)}: ${c.status}"><span>${esc(c.id)}</span></li>`).join("")
      : `<li class="none"><span>no cards yet</span></li>`;
    return `<li class="goal" data-state="${state}" data-when="${slug(g.when)}" style="--gh:${g.hue}">
        <div class="gtop"><span class="gid">${esc(g.id)}</span><b>${esc(g.name)}</b><span class="gwhen">${esc(g.when)}</span></div>
        <div class="gbar"><ol class="channel" role="img" aria-label="${esc(g.id)} ${esc(g.name)}: ${done} of ${mine.length} cards done">${segs}</ol><span class="buoy" aria-hidden="true"></span></div>
        <p class="gnote"><em>${label}</em> ${done}/${mine.length} · ${extra ? `${plural(extra, "follow-up")} open · ` : ""}${inline(g.note)}</p>
      </li>`;
  }).join("\n      ");
}

const TYPE_ICON = {
  Story: '<path d="M4 2h8v12l-4-3-4 3z"/>',
  Bug: '<circle cx="8" cy="8" r="4"/>',
  Task: '<path d="M4 8.5l3 3 5-6" fill="none" stroke="currentColor" stroke-width="2"/>',
  Spike: '<path d="M9.5 1L3 9h4l-1 6 7-8H9z"/>',
};
export const TYPES = Object.keys(TYPE_ICON);
export const typeIcon = (type) => `<span class="ty" data-type="${type}" title="${type}"><svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true">${TYPE_ICON[type]}</svg><span class="sr">${type}</span></span>`;
