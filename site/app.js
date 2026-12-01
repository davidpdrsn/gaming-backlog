import {
  $,
  api,
  bindDialogs,
  byline,
  el,
  openDialog,
  renderCard,
  renderPlatforms,
  renderSaleTags,
  scoreText,
  STATES,
  trailerButton,
} from "./cards.js";

const page = document.body.dataset.page;
let data = await api("GET", "games");
const render = page === "mine" ? renderMine : renderInspiration;

// Changing the list

// `undo`, if given, puts an Undo button in the toast.
async function change(method, path, body, message, undo) {
  try {
    data = await api(method, path, body);
  } catch (e) {
    toast(`Couldn't save: ${e.message}`);
    return;
  }
  render();
  refreshDetails();
  toast(message, undo);
}

const setState = (g, state) => {
  const message = state === "backlog" && !g.list ? `Added ${g.name}` : `${g.name}: ${STATES[state]}`;
  change("PUT", `list/${g.slug}`, { state }, message);
};

function remove(g) {
  if (!g.inspiration && !confirm(`Delete ${g.name}? It isn't in the inspiration set, so this deletes it for good.`)) {
    return;
  }
  change("DELETE", `list/${g.slug}`, null, `Removed ${g.name}`);
}

function setNotInterested(g, value) {
  const path = `not-interested/${g.slug}`;
  if (value) change("PUT", path, null, `Hid ${g.name}`, () => setNotInterested(g, false));
  else change("DELETE", path, null, `${g.name} is back`);
}

// Buttons for a game's place on my list: add it, or move it between states.
function listActions(g) {
  const bar = el("div", { class: "list-actions" });
  const button = (label, onClick, cls = "") => {
    const b = el("button", { class: `state-btn ${cls}` }, label);
    b.addEventListener("click", (e) => {
      e.stopPropagation();
      onClick();
    });
    bar.append(b);
    return b;
  };
  if (!g.list) {
    button("Add to my list", () => setState(g, "backlog"), "state-add");
    button("Add as next", () => setState(g, "next"));
    if (g.notInterested) button("Interested after all", () => setNotInterested(g, false), "state-remove");
    else button("Not interested", () => setNotInterested(g, true), "state-remove");
    return bar;
  }
  for (const [state, label] of Object.entries(STATES)) {
    const b = button(label, () => setState(g, state));
    b.setAttribute("aria-pressed", String(g.list.state === state));
  }
  button("Remove", () => remove(g), "state-remove");
  return bar;
}

let toastTimer;
function toast(message, undo) {
  const t = $("#toast");
  t.replaceChildren(message);
  if (undo) {
    const b = el("button", { class: "toast-action" }, "Undo");
    b.addEventListener("click", () => {
      t.classList.remove("show");
      undo();
    });
    t.append(b);
  }
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), undo ? 5000 : 2200);
}

// My games

function mine(state) {
  return data.games
    .filter((g) => g.list?.state === state)
    .sort((a, b) => b.list.stateAt.localeCompare(a.list.stateAt));
}

function renderMine() {
  const root = $("#mine");
  root.replaceChildren();
  if (!data.games.some((g) => g.list)) {
    root.append(
      el("p", { class: "empty" }, "Your list is empty. Tell the agent about a game you want to play, or add some from "),
    );
    root.lastChild.append(el("a", { href: "inspiration.html" }, "Inspiration"), ".");
    return;
  }

  const next = mine("next");
  root.append(sectionHead("Up next", next.length, "next"));
  if (next.length) {
    const heroes = el("div", { class: "heroes" });
    heroes.append(...next.map(heroCard));
    root.append(heroes);
  } else {
    root.append(el("p", { class: "section-intro" }, "Nothing yet. Tap + Next on a game below and it shows up here."));
  }

  for (const state of ["playing", "backlog", "played", "dropped"]) {
    const games = mine(state);
    if (!games.length) continue;
    root.append(sectionHead(STATES[state], games.length, state));
    const rows = el("div", { class: "rows" });
    rows.append(...games.map(row));
    root.append(rows);
  }
}

function sectionHead(title, count, state) {
  const head = el("div", { class: `section-head section-head-${state}` });
  head.append(el("h2", {}, title), el("span", { class: "count" }, String(count)));
  return head;
}

function heroCard(g) {
  const card = el("article", { class: "hero-card", tabindex: "0" });
  card.addEventListener("click", () => openDetails(g));
  const media = el("div", { class: "card-media" });
  if (g.images.header) media.append(el("img", { src: g.images.header, alt: "", loading: "lazy" }));
  if (g.trailer) media.append(trailerButton(g));
  const body = el("div", { class: "hero-body" });
  body.append(
    el("h3", {}, g.name),
    el("p", { class: "by" }, [byline(g), scoreText(g)].filter(Boolean).join(" · ")),
    renderPlatforms(g),
  );
  const tags = renderSaleTags(g);
  if (tags) body.append(tags);
  const actions = el("div", { class: "hero-actions" });
  for (const [label, state] of [["Start playing", "playing"], ["Not next", "backlog"]]) {
    const b = el("button", { class: "state-btn" }, label);
    b.addEventListener("click", (e) => {
      e.stopPropagation();
      setState(g, state);
    });
    actions.append(b);
  }
  body.append(actions);
  card.append(media, body);
  return card;
}

function row(g) {
  const r = el("article", { class: `row row-${g.list.state}`, tabindex: "0" });
  r.addEventListener("click", () => openDetails(g));
  const text = el("div", { class: "row-text" });
  const meta = el("div", { class: "row-meta" });
  if (scoreText(g)) meta.append(el("span", { class: "row-score" }, scoreText(g)));
  meta.append(renderPlatforms(g));
  const tags = renderSaleTags(g);
  if (tags) meta.append(tags);
  text.append(el("h3", {}, g.name), el("p", { class: "by" }, g.team ?? ""), meta);
  const img = g.images.header ? el("img", { src: g.images.header, alt: "", loading: "lazy" }) : el("div", { class: "row-noimg" });
  r.append(img, text);
  if (g.list.state === "backlog") {
    const b = el("button", { class: "state-btn row-next" }, "+ Next");
    b.addEventListener("click", (e) => {
      e.stopPropagation();
      setState(g, "next");
    });
    r.append(b);
  } else {
    r.append(el("span", { class: "row-more", "aria-hidden": "true" }, "···"));
  }
  return r;
}

// The details dialog shows the full card with every list action.

let detailsSlug = null;

function openDetails(g) {
  detailsSlug = g.slug;
  refreshDetails();
  openDialog($("#game-modal"));
}

function refreshDetails() {
  const modal = $("#game-modal");
  if (!modal || !detailsSlug) return;
  const g = data.games.find((x) => x.slug === detailsSlug);
  if (!g || !g.list) {
    if (modal.open) modal.close();
    return;
  }
  $("#game-title").textContent = g.name;
  $("#game-body").replaceChildren(renderCard(g, listActions(g)));
}

// Inspiration

const filters = { section: "all", tgaOnly: false, showHidden: false, query: "", sort: "curated" };

// A game on my list shows under My games instead, so adding a game moves it
// there, and taking it off the list brings it back here.
function inspirationGames() {
  const sectionOrder = Object.fromEntries(data.sections.map((s, i) => [s.id, i]));
  return data.games
    .filter((g) => g.inspiration && !g.list)
    .map((g) => ({ ...g, order: sectionOrder[g.inspiration.section] * 100 + g.inspiration.position }));
}

function renderInspiration() {
  const games = inspirationGames();
  renderPicks(games.filter((g) => !g.notInterested));
  const hidden = games.filter((g) => g.notInterested).length;
  const showHidden = $("#show-hidden");
  showHidden.hidden = !hidden && !filters.showHidden;
  showHidden.textContent = `Not interested (${hidden})`;
  const visible = sortGames(games.filter(matches));
  const main = $("#sections");
  main.replaceChildren();
  if (filters.sort === "curated") {
    for (const section of data.sections) {
      const list = visible.filter((g) => g.inspiration.section === section.id);
      if (list.length) main.append(renderSection(section, list));
    }
  } else {
    main.append(renderSection({ id: "results", title: "Results", intro: sortLabel() }, visible));
  }
  if (!visible.length) main.append(el("p", { class: "empty" }, "No games match. Try another search or filter."));
}

const COUNT_WORDS = ["none", "one", "two", "three", "four"];

function renderPicks(games) {
  const picks = games.filter((g) => g.inspiration.pick).sort((a, b) => a.order - b.order);
  $("#picks-section").hidden = !picks.length;
  $("#picks-title").textContent = `If you only play ${COUNT_WORDS[picks.length] ?? picks.length}`;
  $("#picks").replaceChildren(
    ...picks.map((g) => {
      const a = el("a", { class: "pick", href: `#${g.slug}` });
      a.append(
        el("img", { src: g.images.header, alt: "", loading: "lazy" }),
        el("span", { class: "pick-name" }, g.name),
        el("span", { class: "pick-meta" }, [g.team, scoreText(g)].filter(Boolean).join(" · ")),
      );
      return a;
    }),
  );
}

function renderSection(section, list) {
  const sec = el("section", { class: `section section-${section.id}` });
  sec.append(sectionHead(section.title, list.length, section.id));
  if (section.intro) sec.append(el("p", { class: "section-intro" }, section.intro));
  const grid = el("div", { class: "grid" });
  for (const g of list) {
    const card = renderCard(g, listActions(g));
    if (g.notInterested) card.classList.add("card-not-interested");
    if (g.inspiration.pick) card.querySelector(".card-media").append(el("span", { class: "ribbon" }, "Start here"));
    grid.append(card);
  }
  sec.append(grid);
  return sec;
}

function matches(g) {
  if (g.notInterested !== filters.showHidden) return false;
  if (filters.section !== "all" && g.inspiration.section !== filters.section) return false;
  if (filters.tgaOnly && !g.inspiration.tga.length) return false;
  if (!filters.query) return true;
  const hay = [g.name, g.team, g.publisher, g.teamNote, g.summary, ...g.genres, ...g.platforms, ...g.inspiration.tga]
    .join(" ")
    .toLowerCase();
  return filters.query
    .toLowerCase()
    .split(/\s+/)
    .every((word) => hay.includes(word));
}

function sortGames(list) {
  const best = (g) => Math.max(g.mc ?? 0, g.oc ?? 0);
  const reviews = (g) => (g.mcReviews ?? 0) + (g.ocReviews ?? 0);
  const by = {
    curated: (a, b) => a.order - b.order,
    score: (a, b) => best(b) - best(a) || reviews(b) - reviews(a),
    reviews: (a, b) => reviews(b) - reviews(a),
    newest: (a, b) => b.released.localeCompare(a.released),
    oldest: (a, b) => a.released.localeCompare(b.released),
    name: (a, b) => a.name.localeCompare(b.name),
  }[filters.sort];
  return [...list].sort(by);
}

function sortLabel() {
  return {
    score: "Sorted by the higher of the Metacritic and OpenCritic scores.",
    reviews: "Sorted by the number of critic reviews on both sites.",
    newest: "Newest releases first.",
    oldest: "Oldest releases first.",
    name: "Sorted by name.",
  }[filters.sort];
}

function bindInspirationControls() {
  for (const chip of document.querySelectorAll("[data-section]")) {
    chip.addEventListener("click", () => {
      filters.section = chip.dataset.section;
      for (const c of document.querySelectorAll("[data-section]")) c.setAttribute("aria-pressed", String(c === chip));
      renderInspiration();
    });
  }
  $("#tga-only").addEventListener("click", (e) => {
    filters.tgaOnly = !filters.tgaOnly;
    e.currentTarget.setAttribute("aria-pressed", String(filters.tgaOnly));
    renderInspiration();
  });
  $("#show-hidden").addEventListener("click", (e) => {
    filters.showHidden = !filters.showHidden;
    e.currentTarget.setAttribute("aria-pressed", String(filters.showHidden));
    renderInspiration();
  });
  $("#search").addEventListener("input", (e) => {
    filters.query = e.target.value.trim();
    renderInspiration();
  });
  $("#sort").addEventListener("change", (e) => {
    filters.sort = e.target.value;
    renderInspiration();
  });
}

bindDialogs();
if (page === "inspiration") bindInspirationControls();
render();
