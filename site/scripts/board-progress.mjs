// How much is delivered and how much is left, by type and by lane. Pure and browser-safe.
// Delivered = closed as completed; outstanding = open; closed for any other reason counts in neither.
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

