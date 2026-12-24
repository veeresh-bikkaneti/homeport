// The board's filters: goal, lane, type and a text search. Pure rules first (tested), then one DOM function.
// The filters live in the page address, so a filtered board can be shared or bookmarked.
export const FILTERS = ["q", "goal", "lane", "type"];

export const readFilters = (search) => {
  const p = new URLSearchParams(search);
  return Object.fromEntries(FILTERS.map((k) => [k, (p.get(k) || "").trim()]));
};

// Keeps any other query the address already had.
export function writeFilters(search, filters) {
  const p = new URLSearchParams(search);
  for (const k of FILTERS) filters[k] ? p.set(k, filters[k]) : p.delete(k);
  const out = p.toString();
  return out ? `?${out}` : "";
}

export const isFiltering = (filters) => FILTERS.some((k) => filters[k]);

export function matches(item, filters) {
  if (["goal", "lane", "type"].some((k) => filters[k] && item[k] !== filters[k])) return false;
  const text = item.text.toLowerCase();
  return filters.q.toLowerCase().split(/\s+/).filter(Boolean).every((word) => text.includes(word));
}

// Hides what does not match inside one view, unfolds what holds a match, and returns the counts.
export function applyFilters(view, filters) {
  const items = [...view.querySelectorAll("[data-item]")];
  const active = isFiltering(filters);
  let shown = 0;
  for (const el of items) {
    const ok = matches({ goal: el.dataset.goal, lane: el.dataset.lane, type: el.dataset.type, text: el.textContent }, filters);
    el.hidden = !ok;
    if (ok) shown += 1;
  }
  if (active) {
    for (const fold of view.querySelectorAll("details.swim, details.more")) {
      const any = Boolean(fold.querySelector("[data-item]:not([hidden])"));
      fold.hidden = !any;
      if (any) fold.open = true;
    }
  }
  return { shown, total: items.length };
}
