// Game cards, the trailer and screenshot dialogs, and small DOM helpers,
// shared by the pages.

export const $ = (sel, root = document) => root.querySelector(sel);

export const STATES = {
  backlog: "Backlog",
  next: "Next",
  playing: "Playing",
  played: "Played",
  dropped: "Dropped",
};

const PLATFORM_LABELS = { pc: "PC", mac: "Mac", ps5: "PS5", switch2: "Switch 2" };
const STORE_LABELS = { steam: "Steam", ps: "PS Store", eshop: "eShop" };

export async function api(method, path, body) {
  const res = await fetch(`api/${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error ?? `status ${res.status}`);
  return data;
}

// `actions` goes at the bottom of the card, such as list state buttons.
export function renderCard(g, actions) {
  const insp = g.inspiration;
  const card = el("article", { class: `card${insp?.caveat ? " card-caveat" : ""}`, id: g.slug });

  const media = el("div", { class: "card-media" });
  if (g.images.header) media.append(el("img", { src: g.images.header, alt: `${g.name} key art`, loading: "lazy" }));
  if (g.trailer) media.append(trailerButton(g));
  card.append(media);

  const body = el("div", { class: "card-body" });
  const title = el("div", { class: "card-title" });
  const names = el("div");
  names.append(el("h3", {}, g.name), el("p", { class: "by" }, byline(g)));
  if (g.teamNote) names.append(el("p", { class: "note" }, g.teamNote));
  title.append(names, renderScores(g));
  body.append(title);

  const meta = el("p", { class: "meta" });
  if (g.released) {
    const date = formatDate(g.released, { year: "numeric" });
    meta.append(upcoming(g) ? el("span", { class: "upcoming" }, `Out ${date}`) : el("span", {}, date));
  }
  const genres = g.genres.filter((x) => x !== "Indie" && x !== "Early Access").slice(0, 3);
  if (genres.length) meta.append(el("span", {}, genres.join(", ")));
  body.append(meta);
  body.append(renderPlatforms(g));
  if (g.prices.length) body.append(renderPrices(g));

  if (insp?.tga.length) {
    const badges = el("ul", { class: "badges", "aria-label": "The Game Awards 2026 nominations" });
    badges.append(...insp.tga.map((t) => el("li", {}, `TGA: ${t}`)));
    body.append(badges);
  }
  if (insp?.caveat) body.append(el("p", { class: "caveat" }, insp.caveat));
  if (insp?.why) body.append(el("p", { class: "why" }, insp.why));
  if (g.summary) body.append(el("p", { class: "summary" }, g.summary));
  if (g.images.screenshots.length) body.append(renderShots(g));
  body.append(renderLinks(g));
  if (actions) body.append(actions);
  card.append(body);
  return card;
}

export function trailerButton(g) {
  const play = el("button", { class: "play", "aria-label": `Play trailer for ${g.name}` });
  play.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg><span>Trailer</span>`;
  play.addEventListener("click", (e) => {
    e.stopPropagation();
    openTrailer(g);
  });
  return play;
}

// The studio and the publisher, or only the studio when it publishes itself.
export function byline(g) {
  return [g.team, g.publisher !== g.team && g.publisher].filter(Boolean).join(" · ");
}

// Whether the game comes out after today.
function upcoming(g) {
  return Boolean(g.released) && g.released.slice(0, 10) > new Date().toLocaleDateString("sv-SE");
}

// "Out 11 Dec" for a game that isn't out yet, with the year when it isn't this
// one, or null for a game that is out.
export function releaseTag(g) {
  if (!upcoming(g)) return null;
  const sameYear = g.released.slice(0, 4) === String(new Date().getFullYear());
  return el("span", { class: "release-tag" }, `Out ${formatDate(g.released, sameYear ? {} : { year: "numeric" })}`);
}

export function renderPlatforms(g) {
  const list = el("ul", { class: "platforms", "aria-label": "Platforms" });
  list.append(...g.platforms.map((p) => el("li", { class: `platform platform-${p}` }, PLATFORM_LABELS[p])));
  return list;
}

// Prices

const onSale = (p) => p.price < p.base;
const discount = (p) => Math.round((100 * (p.base - p.price)) / p.base);

function formatPrice(amount, currency) {
  return new Intl.NumberFormat("da-DK", { style: "currency", currency }).format(amount / 100);
}

function storeUrl(g, store) {
  switch (store) {
    case "steam":
      return `https://store.steampowered.com/app/${g.steamAppId}/`;
    case "ps":
      return `https://store.playstation.com/en-dk/product/${g.psProduct}`;
    case "eshop":
      return g.eshopUrl;
  }
}

// A tag for each store where the game is on sale, or null when it isn't.
export function renderSaleTags(g) {
  const sales = g.prices.filter(onSale);
  if (!sales.length) return null;
  const tags = el("ul", { class: "sale-tags", "aria-label": "On sale" });
  tags.append(...sales.map((p) => el("li", { class: "sale-tag" }, `−${discount(p)}% ${STORE_LABELS[p.store]}`)));
  return tags;
}

function renderPrices(g) {
  const list = el("ul", { class: "prices", "aria-label": "Prices" });
  for (const p of g.prices) {
    const a = el("a", { class: `price${onSale(p) ? " price-sale" : ""}`, href: storeUrl(g, p.store), target: "_blank", rel: "noopener" });
    a.append(el("span", { class: "price-store" }, STORE_LABELS[p.store]), el("span", { class: "price-now" }, formatPrice(p.price, p.currency)));
    if (onSale(p)) {
      a.append(el("s", { class: "price-was" }, formatPrice(p.base, p.currency)), el("span", { class: "price-off" }, `−${discount(p)}%`));
      if (p.saleEnds) a.append(el("span", { class: "price-ends" }, `until ${formatDate(p.saleEnds)}`));
    }
    const item = el("li");
    item.append(a);
    list.append(item);
  }
  return list;
}

export function renderShots(g) {
  const strip = el("div", { class: "shots" });
  g.images.screenshots.forEach((shot, i) => {
    const b = el("button", { class: "shot", "aria-label": `Screenshot ${i + 1} of ${g.name}` });
    b.append(el("img", { src: shot.thumb, alt: "", loading: "lazy" }));
    b.addEventListener("click", () => openShot(g, i));
    strip.append(b);
  });
  return strip;
}

export function renderScores(g) {
  const wrap = el("div", { class: "scores" });
  if (g.mc != null) wrap.append(scoreBox("MC", g.mc, g.mcReviews ? `${g.mcReviews} reviews` : null));
  if (g.oc != null) {
    const detail = [g.ocReviews && `${g.ocReviews} reviews`, g.ocRecommend && `${g.ocRecommend}% rec.`]
      .filter(Boolean)
      .join(", ");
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

export function scoreText(g) {
  return [g.mc != null && `MC ${g.mc}`, g.oc != null && `OC ${g.oc}`].filter(Boolean).join(" · ");
}

function renderLinks(g) {
  const links = el("div", { class: "links" });
  const add = (href, text, cls = "") => {
    if (href) links.append(el("a", { class: `link ${cls}`, href, target: "_blank", rel: "noopener" }, text));
  };
  if (g.trailer) add(`https://www.youtube.com/watch?v=${g.trailer.id}`, "YouTube", "link-yt");
  if (g.steamAppId) add(storeUrl(g, "steam"), "Steam", "link-steam");
  if (g.psProduct) add(storeUrl(g, "ps"), "PS Store");
  if (g.eshopUrl) add(storeUrl(g, "eshop"), "eShop");
  if (g.mcSlug) add(`https://www.metacritic.com/game/${g.mcSlug}/`, "Metacritic");
  if (g.ocPath) add(`https://opencritic.com/game/${g.ocPath}`, "OpenCritic");
  add(g.website, "Website");
  return links;
}

// Dialogs. The page needs the #trailer-modal and #shot-modal markup.

// Focuses the dialog itself, so the close button doesn't open with a focus ring.
export function openDialog(dialog) {
  dialog.showModal();
  dialog.focus();
}

export function bindDialogs() {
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

export function openTrailer(g) {
  $("#trailer-title").textContent = `${g.trailer.title} (${g.trailer.channel})`;
  $("#trailer-link").href = `https://www.youtube.com/watch?v=${g.trailer.id}`;
  const iframe = el("iframe", {
    src: `https://www.youtube-nocookie.com/embed/${g.trailer.id}?autoplay=1&rel=0&playsinline=1`,
    title: g.trailer.title,
    allow: "autoplay; encrypted-media; picture-in-picture; fullscreen",
    allowfullscreen: "",
  });
  $("#trailer-frame").replaceChildren(iframe);
  openDialog($("#trailer-modal"));
}

let shotGame = null;
let shotIndex = 0;

function openShot(g, i) {
  shotGame = g;
  shotIndex = i;
  showShot();
  openDialog($("#shot-modal"));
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

export function formatDate(iso, extra = {}) {
  return new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", ...extra });
}

export function el(tag, attrs = {}, text) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
}
