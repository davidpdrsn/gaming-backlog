// What a game looks like: its row in a list, its details, and its trailer and
// screenshots.

import { isDone, PLATFORMS, score, STATES } from "./lists.js";
import { $, el, formatDate, icon, openDialog } from "./ui.js";

const today = () => new Date().toLocaleDateString("sv-SE");
const upcoming = (g) => Boolean(g.released) && g.released.slice(0, 10) > today();

function image(g, cls) {
  return g.images.header
    ? el("img", { class: cls, src: g.images.header, alt: "", loading: "lazy", draggable: "false" })
    : el("span", { class: `${cls} no-image` });
}

function facts(g, showState) {
  const n = score(g);
  return el(
    "span",
    { class: "facts" },
    n != null && el("b", {}, String(n)),
    showState && g.list.state !== "backlog" && el("span", {}, STATES[g.list.state]),
    g.list?.state === "dropped" && el("span", {}, "Dropped"),
    isDone(g) && g.list.endedOn?.length > 4 && el("span", {}, formatDate(g.list.endedOn)),
    upcoming(g) && el("span", {}, `Out ${formatDate(g.released)}`),
    !isDone(g) && el("span", {}, g.platforms.map((p) => PLATFORMS[p]).join(", ")),
  );
}

// `action` is the button or drag handle on the right.
export function row(g, { onOpen, action, showState }) {
  return el(
    "article",
    { class: `row${g.notInterested && !g.list ? " row-hidden" : ""}`, "data-slug": g.slug },
    el(
      "button",
      { class: "row-open", onclick: onOpen },
      image(g, "thumb"),
      el("span", { class: "row-text" }, el("strong", {}, g.name), el("span", { class: "by" }, g.team ?? ""), facts(g, showState)),
    ),
    action,
  );
}

// The big card of a game I'm playing.
export function playingCard(g, { onOpen, actions }) {
  return el(
    "article",
    { class: "now", "data-slug": g.slug },
    el(
      "button",
      { class: "now-open", onclick: onOpen },
      image(g, "now-img"),
      el("span", { class: "row-text" }, el("strong", {}, g.name), el("span", { class: "by" }, g.team ?? "")),
    ),
    el("div", { class: "now-actions" }, ...actions),
  );
}

// Everything about a game. `controls` go below its name.
export function details(g, controls) {
  const insp = g.inspiration;
  return [
    el(
      "div",
      { class: "cover" },
      image(g, "cover-img"),
      g.trailer &&
        el("button", { class: "play", onclick: () => openTrailer(g), "aria-label": "Play trailer" }, icon("playing"), "Trailer"),
    ),
    el(
      "div",
      { class: "details" },
      el(
        "div",
        { class: "head" },
        el("h2", {}, g.name),
        el("p", { class: "by" }, g.team ?? ""),
        g.teamNote && el("p", { class: "by" }, g.teamNote),
        scores(g),
      ),
      el("div", { class: "controls" }, ...controls),
      el(
        "div",
        { class: "about" },
        insp?.why && el("p", { class: "aside" }, insp.why),
        insp?.caveat && el("p", { class: "aside" }, insp.caveat),
        g.summary && el("p", { class: "summary" }, g.summary),
      ),
      shots(g),
      el(
        "div",
        { class: "side" },
        el(
          "dl",
          { class: "info" },
          ...info("Publisher", g.publisher !== g.team && g.publisher),
          ...info("Platforms", g.platforms.map((p) => PLATFORMS[p]).join(", ")),
          ...info("Genres", g.genres.join(", ")),
          ...info(upcoming(g) ? "Out" : "Released", g.released && formatDate(g.released, { alwaysYear: true })),
          ...info("Game Awards", insp?.tga.join(", ")),
          ...info("Added", g.list && formatDate(g.list.addedAt, { alwaysYear: true })),
        ),
        links(g),
      ),
    ),
  ];
}

const info = (label, value) => (value ? [el("dt", {}, label), el("dd", {}, value)] : []);

function scores(g) {
  const box = (label, value, detail, href) =>
    value != null &&
    el(
      href ? "a" : "div",
      { class: "score", ...(href && { href, target: "_blank", rel: "noopener" }) },
      el("b", {}, String(value)),
      el("span", {}, label, el("small", {}, detail.filter(Boolean).join(", "))),
    );
  const boxes = [
    box("Metacritic", g.mc, [g.mcReviews && `${g.mcReviews} reviews`], g.mcSlug && `https://www.metacritic.com/game/${g.mcSlug}/`),
    box("OpenCritic", g.oc, [g.ocReviews && `${g.ocReviews} reviews`], g.ocPath && `https://opencritic.com/game/${g.ocPath}`),
  ].filter(Boolean);
  return boxes.length > 0 && el("div", { class: "scores" }, ...boxes);
}

function links(g) {
  const all = [
    ["Steam", g.steamAppId && `https://store.steampowered.com/app/${g.steamAppId}/`],
    ["PS Store", g.psProduct && `https://store.playstation.com/en-dk/product/${g.psProduct}`],
    ["eShop", g.eshopUrl],
    // The scores link to their own pages.
    ["Metacritic", g.mc == null && g.mcSlug && `https://www.metacritic.com/game/${g.mcSlug}/`],
    ["OpenCritic", g.oc == null && g.ocPath && `https://opencritic.com/game/${g.ocPath}`],
    ["Website", g.website],
  ];
  return el(
    "div",
    { class: "links" },
    ...all.filter(([, href]) => href).map(([label, href]) => el("a", { href, target: "_blank", rel: "noopener" }, label)),
  );
}

function openTrailer(g) {
  const { id, title, channel } = g.trailer;
  $("#trailer-title").textContent = `${title} (${channel})`;
  $("#trailer-link").href = `https://www.youtube.com/watch?v=${id}`;
  $("#trailer-frame").replaceChildren(
    el("iframe", {
      src: `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0&playsinline=1`,
      title,
      allow: "autoplay; encrypted-media; picture-in-picture; fullscreen",
      allowfullscreen: true,
    }),
  );
  openDialog($("#trailer"), () => $("#trailer-frame").replaceChildren());
}

function shots(g) {
  const all = g.images.screenshots;
  if (!all.length) return null;
  return el(
    "div",
    { class: "shots" },
    ...all.map((shot, i) =>
      el(
        "button",
        { onclick: () => openShots(g, i), "aria-label": `Screenshot ${i + 1}` },
        el("img", { src: shot.thumb, alt: "", loading: "lazy" }),
      ),
    ),
  );
}

// The screenshots side by side, full width, to swipe between. A wide screen
// also has buttons and the arrow keys for it.
function openShots(g, i) {
  const strip = $("#shots-strip");
  strip.replaceChildren(
    ...g.images.screenshots.map((shot, n) =>
      el("img", { src: shot.full, alt: `${g.name}, screenshot ${n + 1}`, style: `background-image: url("${shot.thumb}")` }),
    ),
  );
  openDialog($("#shots"), () => strip.replaceChildren());
  strip.scrollLeft = i * strip.clientWidth;
  markShot();
}

const shotAt = () => Math.round($("#shots-strip").scrollLeft / $("#shots-strip").clientWidth);

function stepShot(by) {
  const strip = $("#shots-strip");
  strip.scrollLeft = (shotAt() + by) * strip.clientWidth;
}

function markShot() {
  const count = $("#shots-strip").children.length;
  if (!count) return;
  $("#shots-step").textContent = `${shotAt() + 1} of ${count}`;
  $("#shots-previous").disabled = shotAt() === 0;
  $("#shots-next").disabled = shotAt() === count - 1;
}

$("#shots-strip").addEventListener("scroll", markShot);
$("#shots-previous").addEventListener("click", () => stepShot(-1));
$("#shots-next").addEventListener("click", () => stepShot(1));
// On the document, since a button that turns disabled loses the focus.
document.addEventListener("keydown", (e) => {
  const by = $("#shots").open && { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!by) return;
  e.preventDefault();
  stepShot(by);
});

