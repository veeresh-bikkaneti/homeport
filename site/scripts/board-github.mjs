// GitHub adapter for the board. Reads stories, tasks and recent label events with the REST API, and writes the
// Action's three moves. fetch is passed in, so the page, the build and the Action share it and tests use a fake.
export const API = "https://api.github.com";

const slim = (i) => ({
  number: i.number, title: i.title, state: i.state, url: i.url, html_url: i.html_url, labels: (i.labels || []).map((l) => (typeof l === "string" ? l : l.name)),
  assignees: (i.assignees || []).map((a) => a.login), state_reason: i.state_reason || null,
  created_at: i.created_at, closed_at: i.closed_at, parent_issue_url: i.parent_issue_url || null,
  milestone: i.milestone ? { title: i.milestone.title, due_on: i.milestone.due_on, created_at: i.milestone.created_at } : null,
});

export function client({ repo, fetch, token = "" }) {
  const headers = { Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", ...(token ? { Authorization: `Bearer ${token}` } : {}) };
  async function call(path, init = {}) {
    const res = await fetch(`${API}/repos/${repo}${path}`, { ...init, headers: { ...headers, ...(init.body ? { "Content-Type": "application/json" } : {}) } });
    if (res.status === 403 || res.status === 429) {
      const reset = Number(res.headers?.get?.("x-ratelimit-reset")) || 0;
      throw new Error(reset ? `GitHub's hourly limit for this network is used up until ${new Date(reset * 1000).toLocaleTimeString()}` : "GitHub refused the request");
    }
    if (!res.ok) throw new Error(`GitHub answered ${res.status} for ${path}`);
    return res.status === 204 ? null : res.json();
  }
  const issues = async (label) => (await call(`/issues?labels=${encodeURIComponent(label)}&state=all&per_page=100`)).filter((i) => !i.pull_request).map(slim);
  return {
    call,
    async load({ eventPages = 1 } = {}) {
      const [stories, tasks, tests] = await Promise.all([issues("story"), issues("task"), issues("test")]);
      const events = [];
      for (let p = 1; p <= eventPages; p += 1) {
        const page = await call(`/issues/events?per_page=100&page=${p}`);
        events.push(...page.filter((e) => e.event === "labeled" && e.label && e.issue).map((e) => ({ event: e.event, label: e.label.name, issue: e.issue.number, at: e.created_at })));
        if (page.length < 100) break;
      }
      return { repo, at: new Date().toISOString(), stories, tasks, tests, events };
    },
    async issue(n) { return slim(await call(`/issues/${n}`)); },
    async subIssues(n) { return (await call(`/issues/${n}/sub_issues?per_page=100`)).map(slim); },
    reopen: (n) => call(`/issues/${n}`, { method: "PATCH", body: JSON.stringify({ state: "open" }) }),
    close: (n) => call(`/issues/${n}`, { method: "PATCH", body: JSON.stringify({ state: "closed", state_reason: "completed" }) }),
    label: (n, label) => call(`/issues/${n}/labels`, { method: "POST", body: JSON.stringify({ labels: [label] }) }),
    comment: (n, body) => call(`/issues/${n}/comments`, { method: "POST", body: JSON.stringify({ body }) }),
  };
}
