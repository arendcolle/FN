// A card's button posts with fetch and the card is swapped for the returned one, so the list does not jump.
document.addEventListener("submit", async (event) => {
  const form = event.target;
  const card = form.closest(".lionet-card[id]");
  if (!card) return;
  event.preventDefault();
  const focused = card.contains(document.activeElement);
  let response;
  try {
    response = await fetch(form.action, {method: "POST", body: new URLSearchParams(new FormData(form)),
      headers: {"X-Requested-With": "fetch"}});
  } catch {
    form.submit();
    return;
  }
  // An Undo answers with the whole results page, a card button with the card; both hold the card by its id.
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const fresh = page.getElementById(card.id);
  if (!response.ok || !fresh) {
    window.location.reload();
    return;
  }
  card.replaceWith(fresh);
  if (focused) fresh.querySelector("button, a")?.focus();
  document.dispatchEvent(new Event("fn:people-changed"));
});

// While the search runs, the list follows the status route; it holds still while the pointer or the focus is on a card.
const live = document.querySelector(".lionet-results__list[data-status]");
let seen = live?.dataset.progress, wanted = seen, held = false;

const busy = () => document.querySelector(".lionet-results__list .lionet-card:hover, .lionet-results__list .lionet-card:focus-within");

// Swaps the list for the state in `wanted`; a held or failed swap leaves `seen` behind, so the next poll tries again.
async function swap() {
  const target = wanted;
  held = Boolean(busy());
  if (held) return;
  const response = await fetch(live.dataset.cards).catch(() => null);
  const fresh = response?.ok && new DOMParser().parseFromString(await response.text(), "text/html")
    .querySelector(".lionet-results__list");
  if (!fresh) return;
  held = Boolean(busy());
  if (held) return;
  // The list keeps its element, so its own scroll and the page's stay where they were.
  const list = document.querySelector(".lionet-results__list");
  const [top, y] = [list.scrollTop, window.scrollY];
  const opened = new Set([...list.querySelectorAll("details.lionet-aside[open]")].map((d) => d.dataset.group));
  const status = list.querySelector("[role=status]");
  const freshStatus = fresh.querySelector("[role=status]");
  const read = fresh.querySelector("template[data-read]");
  const form = document.querySelector(".lionet-search");
  // The status element stays, so a screen reader hears its new words, and a reading line that came late joins the form.
  if (status && freshStatus) {
    status.replaceChildren(...freshStatus.childNodes);
    freshStatus.replaceWith(status);
  }
  list.replaceChildren(...fresh.childNodes);
  for (const group of list.querySelectorAll("details.lionet-aside")) group.open = opened.has(group.dataset.group);
  if (read && form && !form.querySelector(".lionet-search__read")) form.append(read.content.cloneNode(true));
  list.scrollTop = top;
  window.scrollTo(window.scrollX, y);
  document.querySelector(".lionet-results").classList.toggle("lionet-results--no-map", !fresh.hasAttribute("data-placed"));
  document.dispatchEvent(new Event("fn:people-changed"));
  seen = target;
}

async function poll() {
  const response = await fetch(live.dataset.status).catch(() => null);
  const progress = response?.ok ? await response.json() : null;
  if (progress) wanted = `${progress.status} ${progress.version}${progress.looking ? " looking" : ""}`;
  if (wanted !== seen) await swap();
  if (!progress || ["queued", "running"].includes(progress.status) || progress.looking || wanted !== seen) setTimeout(poll, 2000);
}

if (live) {
  for (const type of ["pointerout", "focusout"]) document.addEventListener(type, () => setTimeout(() => held && swap()));
  setTimeout(poll, 2000);
}

// The browser's own scroll restore misses the list panel, so it is saved by address and set back on Back.
const scrollKey = () => `lionet-scroll:${location.pathname}${location.search}`;
const panel = () => document.querySelector(".lionet-results__list");

addEventListener("pagehide", () => {
  try {
    if (panel()) sessionStorage.setItem(scrollKey(), String(panel().scrollTop));
  } catch {}
});

addEventListener("pageshow", (event) => {
  try {
    const back = event.persisted || performance.getEntriesByType("navigation")[0]?.type === "back_forward";
    const saved = sessionStorage.getItem(scrollKey());
    if (back && saved !== null && panel()) panel().scrollTop = Number(saved);
  } catch {}
});
