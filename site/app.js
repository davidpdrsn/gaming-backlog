const state = { section: "all", tgaOnly: false, query: "", sort: "curated" };
const $ = (sel, root = document) => root.querySelector(sel);

const data = await (await fetch("games.json")).json();
const games = data.sections.flatMap((section, s) =>
  section.games.map((game, i) => ({ ...game, sectionId: section.id, order: s * 100 + i })),
);

$("#asof").textContent = `Last updated ${formatDate(data.asOf, { year: "numeric" })}`;
renderPicks();
render();
bindControls();

function renderPicks() {
  $("#picks").replaceChildren(
    ...games
      .filter((g) => g.pick)
      .map((g) => {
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

function render() {
  const visible = sortGames(games.filter(matches));
  const main = $("#sections");
  main.replaceChildren();

  if (state.sort === "curated") {
    for (const section of data.sections) {
      const list = visible.filter((g) => g.sectionId === section.id);
      if (list.length) main.append(renderSection(section, list));
    }
  } else {
    main.append(renderSection({ id: "results", title: "Results", intro: sortLabel() }, visible));
  }

  if (!visible.length) {
    main.append(el("p", { class: "empty" }, "No games match. Try another search or filter."));
  }
}

function renderSection(section, list) {
  const sec = el("section", { class: `section section-${section.id}` });
  const head = el("div", { class: "section-head" });
  head.append(el("h2", {}, section.title), el("span", { class: "count" }, `${list.length}`));
  sec.append(head);
  if (section.intro) sec.append(el("p", { class: "section-intro" }, section.intro));
  const grid = el("div", { class: "grid" });
  grid.append(...list.map(renderCard));
  sec.append(grid);
  return sec;
}

function renderCard(g) {
  const card = el("article", { class: `card${g.caveat ? " card-caveat" : ""}`, id: g.slug });

  const media = el("div", { class: "card-media" });
  if (g.images.header) media.append(el("img", { src: g.images.header, alt: `${g.name} key art`, loading: "lazy" }));
  if (g.trailer) {
    const play = el("button", { class: "play", "aria-label": `Play trailer for ${g.name}` });
    play.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg><span>Trailer</span>`;
    play.addEventListener("click", () => openTrailer(g));
    media.append(play);
  }
  if (g.pick) media.append(el("span", { class: "ribbon" }, "Start here"));
  card.append(media);

  const body = el("div", { class: "card-body" });

  const title = el("div", { class: "card-title" });
  const names = el("div");
  names.append(el("h3", {}, g.name));
  const by = g.publisher && g.publisher !== "Self-published" && g.publisher !== g.team ? `${g.team} · ${g.publisher}` : g.team;
  names.append(el("p", { class: "by" }, by));
  if (g.teamNote) names.append(el("p", { class: "note" }, g.teamNote));
  title.append(names, renderScores(g));
  body.append(title);

  const meta = el("p", { class: "meta" });
  meta.append(el("span", {}, formatDate(g.released, { year: "numeric" })));
  const genres = g.genres.filter((x) => x !== "Indie" && x !== "Early Access").slice(0, 3);
  if (genres.length) meta.append(el("span", {}, genres.join(", ")));
  body.append(meta);

  if (g.tga?.length) {
    const badges = el("ul", { class: "badges", "aria-label": "The Game Awards 2026 nominations" });
    badges.append(...g.tga.map((t) => el("li", {}, `TGA: ${t}`)));
    body.append(badges);
  }

  if (g.caveat) body.append(el("p", { class: "caveat" }, g.caveat));
  body.append(el("p", { class: "summary" }, g.summary));

  if (g.images.screenshots.length) {
    const strip = el("div", { class: "shots" });
    g.images.screenshots.forEach((shot, i) => {
      const b = el("button", { class: "shot", "aria-label": `Screenshot ${i + 1} of ${g.name}` });
      b.append(el("img", { src: shot.thumb, alt: "", loading: "lazy" }));
      b.addEventListener("click", () => openShot(g, i));
      strip.append(b);
    });
    body.append(strip);
  }

  body.append(renderLinks(g));
  card.append(body);
  return card;
}

function renderScores(g) {
  const wrap = el("div", { class: "scores" });
  if (g.mc != null) {
    wrap.append(scoreBox("MC", g.mc, g.mcReviews ? `${g.mcReviews} reviews` : null));
  }
  if (g.oc != null) {
    const detail = [g.ocReviews && `${g.ocReviews} reviews`, g.ocRecommend && `${g.ocRecommend}% rec.`].filter(Boolean).join(", ");
    wrap.append(scoreBox("OC", g.oc, detail || null));
  }
  if (g.mc == null && g.oc == null) wrap.append(scoreBox("MC", "–", "no score"));
  return wrap;
}

function scoreBox(label, value, detail) {
  const tier = typeof value === "number" ? (value >= 90 ? "great" : value >= 85 ? "good" : "ok") : "none";
  const box = el("div", { class: `score score-${tier}`, title: detail ? `${label} ${value}, ${detail}` : `${label} ${value}` });
  box.append(el("span", { class: "score-label" }, label), el("span", { class: "score-value" }, String(value)));
  if (detail) box.append(el("span", { class: "score-detail" }, detail));
  return box;
}

function renderLinks(g) {
  const links = el("div", { class: "links" });
  const add = (href, text, cls = "") => {
    if (!href) return;
    links.append(el("a", { class: `link ${cls}`, href, target: "_blank", rel: "noopener" }, text));
  };
  if (g.trailer) add(`https://www.youtube.com/watch?v=${g.trailer.id}`, "YouTube", "link-yt");
  add(g.steamUrl, "Steam", "link-steam");
  if (g.mcSlug) add(`https://www.metacritic.com/game/${g.mcSlug}/`, "Metacritic");
  if (g.ocPath) add(`https://opencritic.com/game/${g.ocPath}`, "OpenCritic");
  add(g.website, "Website");
  return links;
}

function matches(g) {
  if (state.section !== "all" && g.sectionId !== state.section) return false;
  if (state.tgaOnly && !g.tga?.length) return false;
  if (!state.query) return true;
  const hay = [g.name, g.team, g.publisher, g.teamNote, g.summary, ...(g.genres ?? []), ...(g.tga ?? [])]
    .join(" ")
    .toLowerCase();
  return state.query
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
  }[state.sort];
  return [...list].sort(by);
}

function sortLabel() {
  return {
    score: "Sorted by the higher of the Metacritic and OpenCritic scores.",
    reviews: "Sorted by the number of critic reviews on both sites.",
    newest: "Newest releases first.",
    oldest: "Oldest releases first.",
    name: "Sorted by name.",
  }[state.sort];
}

function bindControls() {
  for (const chip of document.querySelectorAll("[data-section]")) {
    chip.addEventListener("click", () => {
      state.section = chip.dataset.section;
      for (const c of document.querySelectorAll("[data-section]")) c.setAttribute("aria-pressed", String(c === chip));
      render();
    });
  }
  $("#tga-only").addEventListener("click", (e) => {
    state.tgaOnly = !state.tgaOnly;
    e.currentTarget.setAttribute("aria-pressed", String(state.tgaOnly));
    render();
  });
  $("#search").addEventListener("input", (e) => {
    state.query = e.target.value.trim();
    render();
  });
  $("#sort").addEventListener("change", (e) => {
    state.sort = e.target.value;
    render();
  });

  for (const dialog of document.querySelectorAll("dialog")) {
    dialog.addEventListener("click", (e) => {
      if (e.target === dialog || e.target.closest("[data-close]")) dialog.close();
    });
  }
  $("#trailer-modal").addEventListener("close", () => $("#trailer-frame").replaceChildren());
  $("#shot-prev").addEventListener("click", () => stepShot(-1));
  $("#shot-next").addEventListener("click", () => stepShot(1));
  document.addEventListener("keydown", (e) => {
    if (!$("#shot-modal").open) return;
    if (e.key === "ArrowLeft") stepShot(-1);
    if (e.key === "ArrowRight") stepShot(1);
  });
  let touchX = null;
  $("#shot-modal").addEventListener("touchstart", (e) => (touchX = e.touches[0].clientX), { passive: true });
  $("#shot-modal").addEventListener("touchend", (e) => {
    if (touchX == null) return;
    const dx = e.changedTouches[0].clientX - touchX;
    if (Math.abs(dx) > 40) stepShot(dx < 0 ? 1 : -1);
    touchX = null;
  });
}

function openTrailer(g) {
  $("#trailer-title").textContent = `${g.trailer.title} (${g.trailer.channel})`;
  $("#trailer-link").href = `https://www.youtube.com/watch?v=${g.trailer.id}`;
  const iframe = el("iframe", {
    src: `https://www.youtube-nocookie.com/embed/${g.trailer.id}?autoplay=1&rel=0&playsinline=1`,
    title: g.trailer.title,
    allow: "autoplay; encrypted-media; picture-in-picture; fullscreen",
    allowfullscreen: "",
  });
  $("#trailer-frame").replaceChildren(iframe);
  $("#trailer-modal").showModal();
}

let shotGame = null;
let shotIndex = 0;

function openShot(g, i) {
  shotGame = g;
  shotIndex = i;
  showShot();
  $("#shot-modal").showModal();
}

function stepShot(delta) {
  const n = shotGame.images.screenshots.length;
  shotIndex = (shotIndex + delta + n) % n;
  showShot();
}

function showShot() {
  const shot = shotGame.images.screenshots[shotIndex];
  const img = $("#shot-img");
  img.src = shot.thumb;
  img.alt = `${shotGame.name} screenshot ${shotIndex + 1}`;
  const full = new Image();
  full.onload = () => {
    if (img.alt.endsWith(` ${shotIndex + 1}`)) img.src = shot.full;
  };
  full.src = shot.full;
  $("#shot-title").textContent = shotGame.name;
  $("#shot-count").textContent = `${shotIndex + 1} / ${shotGame.images.screenshots.length}`;
}

function scoreText(g) {
  return [g.mc != null && `MC ${g.mc}`, g.oc != null && `OC ${g.oc}`].filter(Boolean).join(" · ");
}

function formatDate(iso, extra = {}) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", ...extra });
}

function el(tag, attrs = {}, text) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
}
