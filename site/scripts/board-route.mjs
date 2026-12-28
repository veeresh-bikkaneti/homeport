// Which view and tab the board shows. The address wins, then the remembered view, then Product. Pure.
export const TABS = ["board", "backlog", "pulls"];
export const VIEW_KEY = "homeport-board-view";
export const TITLES = { product: "How Homeport is going", tech: "Stories, bugs and pull requests" };

export const isRoute = (hash) => ["product", "tech", ...TABS].includes(hash.replace(/^#/, "").split("/")[0]);

export function readRoute(hash, stored = "") {
  const [view, tab] = hash.replace(/^#/, "").split("/");
  if (view === "product" || view === "tech") return { view, tab: TABS.includes(tab) ? tab : "board" };
  if (TABS.includes(view)) return { view: "tech", tab: view }; // links from before the two views
  return { view: stored === "tech" ? "tech" : "product", tab: "board" };
}

export const writeRoute = ({ view, tab }) => (view === "tech" ? `#tech/${tab}` : "#product");
