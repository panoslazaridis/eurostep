/** Browser side of search: load the index once, draw hits, move with arrow keys. */
import type { SearchRow } from "./find";

let index: Promise<SearchRow[]> | null = null;

export function loadSearchIndex(): Promise<SearchRow[]> {
  index ??= fetch("/search-index.json")
    .then((response) => {
      if (!response.ok) throw new Error(`Search index: ${response.status}`);
      return response.json() as Promise<SearchRow[]>;
    })
    .catch((error) => {
      index = null;
      throw error;
    });
  return index;
}

/** Same markup as the server-rendered popular list, styled by `.search-hits`. */
export function drawHits(list: HTMLElement, hits: SearchRow[]): void {
  list.replaceChildren(
    ...hits.map(([href, label, meta]) => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      const name = document.createElement("span");
      const note = document.createElement("small");
      link.href = href;
      name.textContent = label;
      note.textContent = meta;
      link.append(name, note);
      item.append(link);
      return item;
    }),
  );
}

export function moveWithArrows(input: HTMLInputElement, list: HTMLElement): void {
  const move = (event: KeyboardEvent) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    const links = [...list.querySelectorAll("a")];
    if (list.hidden || links.length === 0) return;
    event.preventDefault();
    const at = links.indexOf(document.activeElement as HTMLAnchorElement);
    const next = event.key === "ArrowDown" ? Math.min(links.length - 1, at + 1) : at - 1;
    (links[next] ?? input).focus();
  };
  input.addEventListener("keydown", move);
  list.addEventListener("keydown", move);
}
