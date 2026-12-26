// The four lists and how to search, filter, sort and group them. Nothing
// here touches the page.

export const STATES = {
  playing: "Playing",
  next: "Up next",
  paused: "Paused",
  backlog: "Backlog",
  played: "Played",
  dropped: "Dropped",
};
export const PLATFORMS = { pc: "PC", mac: "Mac", ps5: "PS5", switch2: "Switch 2" };

export const isPlaying = (g) => g.list?.state === "playing";
export const isDone = (g) => g.list?.state === "played" || g.list?.state === "dropped";

// The average of the Metacritic and OpenCritic scores, or null without either.
export function score(g) {
  const scores = [g.mc, g.oc].filter((x) => x != null);
  return scores.length ? Math.round(scores.reduce((a, b) => a + b) / scores.length) : null;
}

const byName = (a, b) => a.name.localeCompare(b.name);
// The highest first, and games without a value last.
const byDesc = (value) => (a, b) => {
  const [x, y] = [value(a), value(b)];
  if (x == null || y == null) return (x == null) - (y == null);
  return x < y ? 1 : x > y ? -1 : 0;
};

const SORTS = {
  name: { label: "Name", by: byName },
  released: { label: "Release date", by: byDesc((g) => g.released) },
  score: { label: "Critic score", by: byDesc(score) },
};

const year = (date) => date?.slice(0, 4);
const yearsDesc = (a, b) => (a === "" ? 1 : b === "" ? -1 : b.localeCompare(a));

// `keys` gives the groups a game is in, `label` names a group and `order`
// sorts the keys. The key "" holds the games without a value.
const GROUPS = {
  none: { label: "None" },
  platform: {
    label: "Platform",
    keys: (g) => g.platforms,
    title: (key) => PLATFORMS[key] ?? "Other",
    order: byIndex(Object.keys(PLATFORMS)),
  },
  genre: {
    label: "Genre",
    keys: (g) => g.genres.slice(0, 1),
    title: (key) => key || "Other",
    order: (a, b) => (a === "" ? 1 : b === "" ? -1 : a.localeCompare(b)),
  },
  released: {
    label: "Release year",
    keys: (g) => [year(g.released) ?? ""],
    title: (key) => key || "No release date",
    order: yearsDesc,
  },
};

function byIndex(list) {
  return (a, b) => list.indexOf(a) - list.indexOf(b);
}

export const VIEWS = {
  playing: {
    title: "Playing",
    includes: isPlaying,
    sorts: { started: { label: "Recently started", by: byDesc((g) => g.list.stateAt) }, ...SORTS },
    groups: GROUPS,
    defaults: { sort: "started", group: "none" },
  },
  backlog: {
    title: "Backlog",
    includes: (g) => g.list && !isPlaying(g) && !isDone(g),
    sorts: { added: { label: "Recently added", by: byDesc((g) => g.list.addedAt) }, ...SORTS },
    groups: {
      state: {
        label: "State",
        keys: (g) => [g.list.state],
        title: (key) => STATES[key],
        order: byIndex(Object.keys(STATES)),
      },
      ...GROUPS,
    },
    defaults: { sort: "added", group: "state" },
  },
  played: {
    title: "Played",
    includes: isDone,
    sorts: {
      ended: { label: "Recently finished", by: byDesc((g) => g.list.endedOn) },
      ...SORTS,
    },
    groups: {
      ended: {
        label: "Year finished",
        keys: (g) => [year(g.list.endedOn) ?? ""],
        title: (key) => key || "Don't remember when",
        order: yearsDesc,
      },
      ...GROUPS,
    },
    defaults: { sort: "ended", group: "ended" },
  },
  // A game on my list shows under one of the other tabs instead, so adding a
  // game moves it there, and taking it off the list brings it back here.
  inspiration: {
    title: "Inspiration",
    includes: (g) => g.inspiration && !g.list,
    sorts: {
      // The newest batch first, each batch in the order it was curated in.
      added: {
        label: "Recently added",
        by: (a, b) => b.inspiration.added.localeCompare(a.inspiration.added) || a.inspiration.position - b.inspiration.position,
      },
      ...SORTS,
    },
    groups: {
      ...GROUPS,
      source: {
        label: "Source",
        keys: (g) => [g.inspiration.section],
        title: (key, sections) => sections.find((s) => s.id === key).title,
        order: (a, b) => a.localeCompare(b),
      },
    },
    defaults: { sort: "added", group: "none" },
  },
};

export const NO_FILTERS = { platforms: [], genres: [], awards: false, hidden: false };

export function filterCount(options) {
  return options.platforms.length + options.genres.length + options.awards + options.hidden;
}

export function matches(g, options, query) {
  if (g.inspiration && !g.list && g.notInterested !== options.hidden) return false;
  if (options.awards && !g.inspiration?.tga.length) return false;
  if (options.platforms.length && !options.platforms.some((p) => g.platforms.includes(p))) return false;
  if (options.genres.length && !options.genres.some((x) => g.genres.includes(x))) return false;
  if (!query) return true;
  const hay = plain([g.name, g.team, g.publisher, ...g.genres, ...g.tags, ...g.platforms.map((p) => PLATFORMS[p])].join(" "));
  return plain(query).split(/\s+/).every((word) => hay.includes(word));
}

// Lower case without accents, so "pokemon" finds "Pokémon".
const plain = (s) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

// The groups a view shows, as [{key, title, games}], each with its games sorted.
export function arrange(data, viewName, options, query) {
  const view = VIEWS[viewName];
  const group = view.groups[options.group];
  const games = data.games
    .filter((g) => view.includes(g) && matches(g, options, query))
    .sort((a, b) => view.sorts[options.sort].by(a, b) || byName(a, b));
  if (!group.keys) return games.length ? [{ key: "all", title: null, games }] : [];
  const groups = new Map();
  for (const g of games) {
    const keys = group.keys(g);
    for (const key of keys.length ? keys : [""]) {
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(g);
    }
  }
  // Up next keeps the order I gave it.
  if (options.group === "state") groups.get("next")?.sort((a, b) => a.list.position - b.list.position);
  return [...groups]
    .sort(([a], [b]) => group.order(a, b))
    .map(([key, games]) => ({ key, title: group.title(key, data.sections), games }));
}

// How many of a view's games each platform and genre has, for the filters.
export function facets(data, viewName, options) {
  const games = data.games.filter((g) => VIEWS[viewName].includes(g) && matches(g, { ...options, platforms: [], genres: [] }, ""));
  const count = (values) => {
    const counts = {};
    for (const v of games.flatMap(values)) counts[v] = (counts[v] ?? 0) + 1;
    return counts;
  };
  return { platforms: count((g) => g.platforms), genres: count((g) => g.genres) };
}
