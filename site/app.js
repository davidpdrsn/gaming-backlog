// The page: four lists behind the tabs, the search and options bar, and the
// sheets for a game and for its state.

import { details, playingCard, row } from "./game.js";
import { arrange, facets, filterCount, isDone, matches, NO_FILTERS, PLATFORMS, STATES, VIEWS } from "./lists.js";
import { $, api, closeDialog, el, icon, openDialog, toast } from "./ui.js";

let data = await api("GET", "games");
let view = location.hash.slice(1) in VIEWS ? location.hash.slice(1) : "backlog";
let query = "";
const scroller = $("#scroller");
const collapsed = new Set();
const scrolled = {};

// Each view's sorting, grouping and filters, which the phone remembers.
const PREFS = "games-options";
const options = Object.fromEntries(Object.keys(VIEWS).map((v) => [v, loadOptions(v)]));

function loadOptions(name) {
  const { defaults, sorts, groups } = VIEWS[name];
  const saved = { ...NO_FILTERS, ...defaults, ...JSON.parse(localStorage.getItem(PREFS) ?? "{}")[name] };
  if (!(saved.sort in sorts)) saved.sort = defaults.sort;
  if (!(saved.group in groups)) saved.group = defaults.group;
  return saved;
}

function setOptions(changes) {
  Object.assign(options[view], changes);
  localStorage.setItem(PREFS, JSON.stringify(options));
  render();
}

// Changing the list

async function change(method, path, body, message, undo) {
  try {
    data = await api(method, path, body);
  } catch (e) {
    toast(`Couldn't save: ${e.message}`);
    render();
    return;
  }
  render();
  renderDetails();
  if (message) toast(message, undo);
}

// Puts a game back where it was before a change.
function undoTo(g) {
  return async () => {
    if (g.list) return change("PUT", `list/${g.slug}`, { restore: g.list });
    await change("DELETE", `list/${g.slug}`);
    if (g.notInterested) await change("PUT", `not-interested/${g.slug}`);
  };
}

function setState(g, state) {
  if (g.list?.state === state) return;
  change("PUT", `list/${g.slug}`, { state }, `${g.name}: ${STATES[state]}`, undoTo(g));
}

function remove(g) {
  // A game outside the inspiration set is deleted, which can't be undone.
  if (!g.inspiration && !confirm(`Delete ${g.name}? It isn't in Inspiration, so this deletes it for good.`)) return;
  change("DELETE", `list/${g.slug}`, null, `Removed ${g.name}`, g.inspiration && undoTo(g));
}

function setNotInterested(g, value) {
  const message = value ? `Hid ${g.name}` : `${g.name} is back`;
  change(value ? "PUT" : "DELETE", `not-interested/${g.slug}`, null, message, () => setNotInterested(g, !value));
}

// The list

function render() {
  const { title } = VIEWS[view];
  const opts = options[view];
  const total = data.games.filter((g) => VIEWS[view].includes(g) && !(view === "inspiration" && g.notInterested)).length;
  const groups = arrange(data, view, opts, query);
  const shown = new Set(groups.flatMap((g) => g.games)).size;
  const narrowed = query || filterCount(opts);

  $("#title").textContent = title;
  $("#count").textContent = narrowed ? `${shown} found` : total;
  $("#clear").hidden = !filterCount(opts);
  const badge = $("#badge");
  badge.textContent = filterCount(opts);
  badge.hidden = !filterCount(opts);
  for (const tab of document.querySelectorAll("[data-view]")) {
    tab.toggleAttribute("aria-current", tab.dataset.view === view);
  }

  $("#list").replaceChildren(...groups.map((g) => section(g, narrowed)));
  if (!groups.length) $("#list").append(el("p", { class: "empty" }, narrowed ? "No games match." : EMPTY[view]));
  if (query) $("#list").append(...elsewhere());
}

// Searching one list also says how many games the others have.
function elsewhere() {
  return Object.keys(VIEWS)
    .filter((v) => v !== view)
    .map((v) => [v, data.games.filter((g) => VIEWS[v].includes(g) && matches(g, NO_FILTERS, query)).length])
    .filter(([, n]) => n)
    .map(([v, n]) => el("button", { class: "elsewhere", onclick: () => show(v) }, `${n} in ${VIEWS[v].title}`, icon("chevron")));
}

function show(name) {
  scrolled[view] = scroller.scrollTop;
  view = name;
  history.replaceState(history.state, "", `#${view}`);
  render();
  scroller.scrollTo(0, query ? 0 : (scrolled[view] ?? 0));
}

const EMPTY = {
  playing: "Not playing anything right now. Mark a game Playing to see it here.",
  backlog: "Nothing here yet. Add games from Inspiration, or name one in the chat.",
  played: "Nothing here yet. Mark a game Played, or send a list of games you've played in the chat.",
  inspiration: "Nothing left to consider. The next search adds more.",
};

function section({ key, title, games }, narrowed) {
  const byState = view === "backlog" && options.backlog.group === "state";
  const canOrder = byState && key === "next" && !narrowed && games.length > 1;
  const items =
    view === "playing"
      ? games.map((g) => playingCard(g, { onOpen: openGame, actions: playingActions(g) }))
      : games.map((g) => row(g, { onOpen: openGame, action: rowAction(g), grip: canOrder && grip(g) }));
  const rows = el("div", { class: "rows" }, ...items);
  if (title == null) return rows;
  const id = `${view}/${options[view].group}/${key}`;
  const group = el(
    "details",
    { class: "group", open: !collapsed.has(id) },
    el("summary", {}, el("h2", {}, title), el("span", { class: "count" }, String(games.length)), icon("chevron")),
    rows,
  );
  group.addEventListener("toggle", () => (group.open ? collapsed.delete(id) : collapsed.add(id)));
  return group;
}

function rowAction(g) {
  if (g.list) {
    return el(
      "button",
      { class: `row-action is-${g.list.state}`, "aria-label": `${STATES[g.list.state]}. Move ${g.name}`, onclick: () => openStates(g) },
      icon(g.list.state),
    );
  }
  if (g.notInterested) {
    return el("button", { class: "row-action text", onclick: () => setNotInterested(g, false) }, "Bring back");
  }
  return el(
    "button",
    { class: "row-action is-add", "aria-label": `Add ${g.name} to the backlog`, onclick: () => setState(g, "backlog") },
    icon("add"),
  );
}

function playingActions(g) {
  return [
    el("button", { class: "primary", onclick: () => setState(g, "played") }, icon("played"), "Played it"),
    el("button", { onclick: () => setState(g, "paused") }, icon("paused"), "Pause"),
    el("button", { onclick: () => openStates(g), "aria-label": `Move ${g.name}` }, "More"),
  ];
}

// Dragging a game in Up next by its grip. The other rows move out of the way
// in the page itself, and the dragged one follows the finger.
function grip(g) {
  const handle = el("button", { class: "grip", "aria-label": `Reorder ${g.name}` }, icon("grip"));
  handle.addEventListener("pointerdown", (down) => {
    down.preventDefault();
    const dragged = handle.closest(".row");
    const list = dragged.parentElement;
    const slugs = () => [...list.children].map((r) => r.dataset.slug);
    const before = slugs().join();
    let startY = down.clientY;
    handle.setPointerCapture(down.pointerId);
    dragged.classList.add("dragged");
    const move = (e) => {
      const { previousElementSibling: above, nextElementSibling: below } = dragged;
      if (below && e.clientY - startY > below.offsetHeight / 2) {
        startY += below.offsetHeight;
        dragged.before(below);
      } else if (above && startY - e.clientY > above.offsetHeight / 2) {
        startY -= above.offsetHeight;
        dragged.after(above);
      }
      dragged.style.transform = `translateY(${e.clientY - startY}px)`;
    };
    const drop = () => {
      handle.removeEventListener("pointermove", move);
      dragged.classList.remove("dragged");
      dragged.style.transform = "";
      if (slugs().join() !== before) change("PUT", "next-order", { slugs: slugs() });
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("lostpointercapture", drop, { once: true });
  });
  return handle;
}

// The sheet that moves a game to another state

function openStates(g) {
  const pick = (action) => () => {
    closeDialog();
    action();
  };
  $("#states-title").textContent = g.name;
  $("#states-body").replaceChildren(
    ...Object.entries(STATES).map(([state, label]) =>
      el("button", { "aria-pressed": String(g.list.state === state), onclick: pick(() => setState(g, state)) }, icon(state), label),
    ),
    el("button", { class: "danger", onclick: pick(() => remove(g)) }, icon("remove"), "Remove from my list"),
  );
  openDialog($("#states"));
}

// The sheet with everything about a game

// The games to step through: those the list showed when I opened one, in its
// order. It stays the same when a game I change moves elsewhere in the list.
let steps = [];
let step = 0;
const openSlug = () => steps[step];

const visibleRows = () =>
  [...document.querySelectorAll("#list [data-slug]")].filter((row) => !row.closest("details:not([open])"));

function openGame(e) {
  const rows = visibleRows();
  const opened = rows.indexOf(e.currentTarget.closest("[data-slug]"));
  steps = rows.map((row) => row.dataset.slug);
  step = opened;
  renderDetails();
  openDialog($("#game"), () => {
    // Leave the list at the game I stepped to.
    if (step !== opened) {
      // A game can be in several groups, so prefer its row in the same place.
      const rows = visibleRows();
      const isStep = (row) => row?.dataset.slug === openSlug();
      const row = isStep(rows[step]) ? rows[step] : rows.find(isStep);
      row?.scrollIntoView({ block: "center" });
    }
    steps = [];
    step = 0;
  });
}

function stepTo(n) {
  step = n;
  renderDetails();
  $("#game").scrollTop = 0;
}

function renderDetails() {
  if (!openSlug()) return;
  const g = data.games.find((x) => x.slug === openSlug());
  if (!g) return closeDialog();
  $("#game").setAttribute("aria-label", g.name);
  $("#game-body").replaceChildren(...details(g, controls(g)));
  $("#game-steps").hidden = steps.length < 2;
  $("#game-step").textContent = `${step + 1} of ${steps.length}`;
  $("#game-previous").disabled = step === 0;
  $("#game-next").disabled = step === steps.length - 1;
}

$("#game-previous").addEventListener("click", () => stepTo(step - 1));
$("#game-next").addEventListener("click", () => stepTo(step + 1));

function controls(g) {
  const button = (state, label = STATES[state]) =>
    el("button", { "aria-pressed": String(g.list?.state === state), onclick: () => setState(g, state) }, icon(state), label);
  const states = el("div", { class: "state-grid" }, ...Object.keys(STATES).map((s) => button(s)));
  if (g.list) {
    return [states, isDone(g) && endedOn(g), el("button", { class: "quiet danger", onclick: () => remove(g) }, "Remove from my list")];
  }
  return [
    states,
    el(
      "button",
      { class: "quiet", onclick: () => setNotInterested(g, !g.notInterested) },
      g.notInterested ? "Interested after all" : "Not interested",
    ),
  ];
}

function endedOn(g) {
  const date = g.list.endedOn;
  const input = el("input", { type: "date", value: date?.length > 4 ? date : null });
  input.addEventListener("change", () => change("PUT", `list/${g.slug}`, { endedOn: input.value || null }, "Date saved", undoTo(g)));
  return el(
    "label",
    { class: "ended" },
    g.list.state === "played" ? "Finished" : "Dropped",
    date?.length === 4 && el("b", {}, date),
    input,
  );
}

// The sort, group and filter sheet

function renderOptions() {
  const { sorts, groups } = VIEWS[view];
  const opts = options[view];
  const counts = facets(data, view, opts);
  const set = (changes) => {
    setOptions(changes);
    renderOptions();
  };
  const chip = (label, on, onclick, count) =>
    el("button", { class: "chip", "aria-pressed": String(on), onclick }, label, count != null && el("small", {}, String(count)));
  const choose = (key, choices) =>
    Object.entries(choices).map(([id, { label }]) => chip(label, opts[key] === id, () => set({ [key]: id })));
  const toggles = (key, names) =>
    names
      .filter((n) => counts[key][n] || opts[key].includes(n))
      .map((n) => {
        const on = opts[key].includes(n);
        const next = on ? opts[key].filter((x) => x !== n) : [...opts[key], n];
        return chip(PLATFORMS[n] ?? n, on, () => set({ [key]: next }), counts[key][n] ?? 0);
      });
  const field = (label, chips) => chips.length > 0 && el("fieldset", {}, el("legend", {}, label), el("div", { class: "chips" }, ...chips));

  $("#options-body").replaceChildren(
    ...[
      field("Sort by", choose("sort", sorts)),
      field("Group by", choose("group", groups)),
      field("Platform", toggles("platforms", Object.keys(PLATFORMS))),
      field("Genre", toggles("genres", [...new Set([...Object.keys(counts.genres), ...opts.genres])].sort())),
      view === "inspiration" &&
        field("Show only", [
          chip("Game Awards nominees", opts.awards, () => set({ awards: !opts.awards })),
          chip("Not interested", opts.hidden, () => set({ hidden: !opts.hidden })),
        ]),
    ].filter(Boolean),
  );
  const shown = new Set(arrange(data, view, opts, query).flatMap((g) => g.games)).size;
  $("#options-done").textContent = shown === 1 ? "Show 1 game" : `Show ${shown} games`;
}

// The bar at the bottom

for (const slot of document.querySelectorAll("[data-icon]")) slot.replaceWith(icon(slot.dataset.icon));

$("#options-button").addEventListener("click", () => {
  renderOptions();
  openDialog($("#options"));
});
$("#options-reset").addEventListener("click", () => {
  setOptions({ ...NO_FILTERS, ...VIEWS[view].defaults });
  renderOptions();
});
$("#clear").addEventListener("click", () => setOptions(NO_FILTERS));

// Searching. The field I type in sits right above the keyboard. iOS pushes the
// whole page up when a field gets the focus where the keyboard will cover it,
// so the field gets the focus unseen at the top of the screen, and moves down
// and shows once the keyboard's height is known.

const search = $("#search");
const viewport = window.visualViewport;
let placeTimer;

function setQuery(value) {
  query = value.trim();
  for (const button of document.querySelectorAll(".search-clear")) button.hidden = !value;
  $("#search-label").textContent = query || "Search";
  render();
  scroller.scrollTo(0, 0);
}

function placeSearch() {
  if (document.activeElement !== search) return;
  // Without a keyboard on the screen, the field covers the button for it.
  const height = document.documentElement.clientHeight;
  const covered = height - viewport.height - viewport.offsetTop;
  const above = Math.max(covered, height - $(".tools").getBoundingClientRect().bottom - 10);
  document.body.style.setProperty("--keyboard", `${above}px`);
  document.body.classList.add("typing");
}

$("#search-open").addEventListener("click", () => {
  search.focus({ preventScroll: true });
  placeTimer = setTimeout(placeSearch, 600);
});
viewport.addEventListener("resize", placeSearch);
viewport.addEventListener("scroll", placeSearch);
search.addEventListener("blur", () => {
  clearTimeout(placeTimer);
  document.body.classList.remove("typing");
});
search.addEventListener("input", () => setQuery(search.value));
for (const button of document.querySelectorAll(".search-clear")) {
  // Keeps the focus in the field, and with it the keyboard.
  button.addEventListener("mousedown", (e) => e.preventDefault());
  button.addEventListener("click", () => {
    search.value = "";
    setQuery("");
  });
}
// The keyboard goes away with its search key and when I scroll the results.
$("#searchbar").addEventListener("submit", (e) => {
  e.preventDefault();
  search.blur();
});
scroller.addEventListener("touchmove", () => search.blur(), { passive: true });

for (const tab of document.querySelectorAll("[data-view]")) {
  tab.addEventListener("click", () => {
    if (tab.dataset.view === view) return scroller.scrollTo({ top: 0, behavior: "smooth" });
    show(tab.dataset.view);
  });
}

// The Home Screen app stays open for days, so catch up when it's back in view.
document.addEventListener("visibilitychange", async () => {
  if (document.visibilityState !== "visible") return;
  try {
    data = await api("GET", "games");
  } catch {
    return; // Offline: keep showing what it has.
  }
  render();
  renderDetails();
});

render();
