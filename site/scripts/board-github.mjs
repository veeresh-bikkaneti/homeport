// GitHub adapter for the board. Reads every issue (all pages), the recent label events, and writes the Action's
// moves. fetch is passed in, so the page, the build and the Action share it and tests use a fake.
// Children (tasks and tests) come from each issue's parent_issue_url in the same pages, so the page never makes
// one sub_issues call per story: at 36 stories that would use most of the 60 anonymous requests an hour.
export const API = "https://api.github.com";
export const PAGE = 100;
const MAX_PAGES = 50;

const names = (labels) => (labels || []).map((l) => (typeof l === "string" ? l : l.name));

const slim = (i) => ({
  number: i.number, title: i.title, state: i.state, url: i.url, html_url: i.html_url, labels: names(i.labels),
  assignees: (i.assignees || []).map((a) => a.login), state_reason: i.state_reason || null,
  created_at: i.created_at, closed_at: i.closed_at, parent_issue_url: i.parent_issue_url || null,
  milestone: i.milestone ? { title: i.milestone.title, due_on: i.milestone.due_on, created_at: i.milestone.created_at, state: i.milestone.state || "open" } : null,
});

// Events from two reads (the snapshot's and the live one) become one list; the same event is kept once.
export function mergeEvents(...lists) {
  const seen = new Map();
  for (const e of lists.flat()) seen.set(`${e.issue}|${e.label}|${e.at}`, e);
  return [...seen.values()].sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : 0));
}

export function client({ repo, fetch, token = "" }) {
  const headers = { Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", ...(token ? { Authorization: `Bearer ${token}` } : {}) };
  let requests = 0;
  async function call(path, init = {}) {
    requests += 1;
    const res = await fetch(`${API}/repos/${repo}${path}`, { ...init, headers: { ...headers, ...(init.body ? { "Content-Type": "application/json" } : {}) } });
    if (res.status === 403 || res.status === 429) {
      const reset = Number(res.headers?.get?.("x-ratelimit-reset")) || 0;
      throw new Error(reset ? `GitHub's hourly limit for this network is used up until ${new Date(reset * 1000).toLocaleTimeString()}` : "GitHub refused the request");
    }
    if (!res.ok) throw new Error(`GitHub answered ${res.status} for ${path}`);
    return res.status === 204 ? null : res.json();
  }
  // Every page of a list. A short page is the last one, so a repo with 101 issues is read in full.
  async function every(path) {
    const out = [];
    for (let p = 1; p <= MAX_PAGES; p += 1) {
      const batch = await call(`${path}${path.includes("?") ? "&" : "?"}per_page=${PAGE}&page=${p}`);
      out.push(...batch);
      if (batch.length < PAGE) return out;
    }
    throw new Error(`more than ${MAX_PAGES * PAGE} issues; the board stops rather than show part of them`);
  }
  // The one request releases cost. A failure only means the release cards keep the build's copy.
  async function releases() {
    try {
      const list = await call("/releases?per_page=10");
      return list.filter((r) => !r.draft && r.tag_name).map((r) => ({ tag: r.tag_name, date: r.published_at, url: r.html_url, prerelease: Boolean(r.prerelease) }));
    } catch {
      return null;
    }
  }
  return {
    call,
    get requests() { return requests; },
    // One read. Stories are issues labelled story; bugs without the story label are work items too (kind "bug"),
    // open or closed, so a fixed bug moves to Closed instead of vanishing. leftOut names every open issue the board
    // cannot place, so nothing goes missing in silence.
    async load({ eventPages = 1, since = null, snapshotEvents = [] } = {}) {
      const listed = await every("/issues?state=all");
      const raw = listed.filter((i) => !i.pull_request).map(slim);
      // The issue list carries pull requests too, so the Pull requests tab costs no request of its own.
      const pulls = listed.filter((i) => i.pull_request).map((i) => ({ number: i.number, title: i.title, state: i.state, merged_at: i.pull_request.merged_at || null, html_url: i.html_url }));
      const has = (i, label) => i.labels.includes(label);
      const stories = raw.filter((i) => has(i, "story")).map((i) => ({ ...i, kind: "story" }));
      const bugs = raw.filter((i) => has(i, "bug") && !has(i, "story") && !has(i, "task") && !has(i, "test") && !i.parent_issue_url).map((i) => ({ ...i, kind: "bug" }));
      const children = raw.filter((i) => !has(i, "story") && (i.parent_issue_url || has(i, "task") || has(i, "test")));
      const tests = children.filter((i) => has(i, "test"));
      const tasks = children.filter((i) => !has(i, "test"));
      const placed = new Set([...stories, ...bugs].map((i) => i.url));
      const leftOut = raw.filter((i) => i.state === "open" && !placed.has(i.url) && !placed.has(i.parent_issue_url)).map(({ number, title, html_url }) => ({ number, title, html_url }));
      const fresh = [];
      for (let p = 1; p <= eventPages; p += 1) {
        const page = await call(`/issues/events?per_page=${PAGE}&page=${p}`);
        fresh.push(...page.filter((e) => e.event === "labeled" && e.label && e.issue).map((e) => ({ event: e.event, label: e.label.name, issue: e.issue.number, at: e.created_at })));
        const oldest = page.length ? page[page.length - 1].created_at : "";
        if (page.length < PAGE || (since && oldest < since)) break;
      }
      // Every issue, open or closed, in the few fields the counts and cards read. Same pages, so no extra request.
      const all = raw.map(({ milestone, ...i }) => ({ ...i, milestone: milestone?.title || null }));
      return { repo, at: new Date().toISOString(), stories: [...stories, ...bugs], tasks, tests, leftOut, all, pulls, releases: await releases(), events: mergeEvents(snapshotEvents, fresh) };
    },
    async issue(n) { return slim(await call(`/issues/${n}`)); },
    async subIssues(n) { return (await call(`/issues/${n}/sub_issues?per_page=100`)).map(slim); },
    reopen: (n) => call(`/issues/${n}`, { method: "PATCH", body: JSON.stringify({ state: "open" }) }),
    close: (n) => call(`/issues/${n}`, { method: "PATCH", body: JSON.stringify({ state: "closed", state_reason: "completed" }) }),
    label: (n, label) => call(`/issues/${n}/labels`, { method: "POST", body: JSON.stringify({ labels: [label] }) }),
    comment: (n, body) => call(`/issues/${n}/comments`, { method: "POST", body: JSON.stringify({ body }) }),
  };
}
