// Run by .github/workflows/board-rules.yml on issue events. Finds the story the event touched (the issue itself,
// or its parent) and applies board-rules.decide: reopen a story closed with open tasks, close a story whose tasks
// are all done, mark a story active when a task starts. Needs GITHUB_TOKEN, GITHUB_REPOSITORY and ISSUE_NUMBER.
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { client } from "./board-github.mjs";
import { decide, has, LABEL } from "./board-rules.mjs";

export async function enforce({ gh, number, log = console.log }) {
  let issue = await gh.issue(number);
  if (!has(issue, LABEL.story)) {
    if (!issue.parent_issue_url) return log(`#${number} is not a story and has no parent story: nothing to do`);
    issue = await gh.issue(Number(issue.parent_issue_url.split("/").pop()));
    if (!has(issue, LABEL.story)) return log(`#${issue.number} is a parent but not labelled story: nothing to do`);
  }
  const tasks = await gh.subIssues(issue.number);
  const acts = decide(issue, tasks);
  for (const a of acts) {
    if (a.act === "reopen") {
      await gh.reopen(issue.number);
      await gh.comment(issue.number, `Reopened: ${a.why}. A story closes only when every task under it is done.`);
    } else if (a.act === "close") {
      await gh.close(issue.number);
      await gh.comment(issue.number, `Closed: ${a.why}.`);
    } else if (a.act === "label") {
      await gh.label(issue.number, a.label);
    }
    log(`#${issue.number}: ${a.act} (${a.why})`);
  }
  if (!acts.length) log(`#${issue.number}: already follows the rules`);
  return acts;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { GITHUB_TOKEN: token, GITHUB_REPOSITORY: repo, ISSUE_NUMBER: n } = process.env;
  if (!token || !repo || !n) { console.error("needs GITHUB_TOKEN, GITHUB_REPOSITORY and ISSUE_NUMBER"); process.exit(2); }
  enforce({ gh: client({ repo, fetch, token }), number: Number(n) }).catch((e) => { console.error(e.message); process.exit(1); });
}
