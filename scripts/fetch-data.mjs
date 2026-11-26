// Enriches data/games.source.json with Steam store data, screenshots and a
// YouTube trailer, and writes site/games.json plus images under site/img/.
import { readFile, writeFile, mkdir, access } from "node:fs/promises";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const siteDir = path.join(root, "site");
const source = JSON.parse(await readFile(path.join(root, "data/games.source.json"), "utf8"));
const overrides = JSON.parse(await readFile(path.join(root, "data/overrides.json"), "utf8").catch(() => "{}"));

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const slugify = (s) =>
  s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const norm = (s) => slugify(s).replace(/-/g, "");

const steamHeaders = {
  "Accept-Language": "en-US",
  Cookie: "birthtime=0; lastagecheckage=1-0-1990; mature_content=1; wants_mature_content=1",
};
const cacheDir = path.join(root, "data/cache");

async function cached(key, fn) {
  const file = path.join(cacheDir, `${slugify(key)}.json`);
  try {
    return JSON.parse(await readFile(file, "utf8"));
  } catch {}
  const value = await fn();
  if (value != null) {
    await mkdir(cacheDir, { recursive: true });
    await writeFile(file, JSON.stringify(value));
  }
  return value;
}

async function getJson(url, tries = 4) {
  let lastError;
  for (let i = 0; i < tries; i++) {
    try {
      const res = await fetch(url, { headers: steamHeaders });
      if (res.ok) return await res.json();
      lastError = new Error(`status ${res.status}`);
    } catch (e) {
      lastError = e;
    }
    await sleep(3000 * (i + 1));
  }
  throw new Error(`GET ${url} failed: ${lastError}`);
}

async function download(url, file) {
  try {
    await access(file);
    return;
  } catch {}
  const res = await fetch(url, { headers: steamHeaders });
  if (!res.ok) throw new Error(`download ${url}: ${res.status}`);
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, Buffer.from(await res.arrayBuffer()));
}

async function findSteamApp(game) {
  const search = await getJson(
    `https://store.steampowered.com/api/storesearch/?term=${encodeURIComponent(game.steam)}&cc=us&l=en`,
  );
  const items = (search.items ?? []).filter((it) => !/demo|soundtrack|prologue/i.test(it.name));
  const exact = items.find((it) => norm(it.name) === norm(game.name));
  return (exact ?? items[0])?.id ?? null;
}

async function steamDetails(appId) {
  const data = await getJson(`https://store.steampowered.com/api/appdetails?appids=${appId}&cc=us&l=en`);
  return data[appId]?.success ? data[appId].data : null;
}

async function youtubeTrailer(game) {
  const q = `${game.name} ${game.team} trailer`;
  let html;
  try {
    const res = await fetch(`https://www.youtube.com/results?search_query=${encodeURIComponent(q)}`, {
      headers: { "Accept-Language": "en-US", Cookie: "CONSENT=YES+1; SOCS=CAI" },
    });
    html = await res.text();
  } catch (e) {
    console.warn(`  youtube search failed for ${game.name}: ${e.message}`);
    return null;
  }
  const match = html.match(/var ytInitialData = (\{.*?\});<\/script>/s);
  if (!match) return null;
  const videos = [];
  (function walk(node) {
    if (!node || typeof node !== "object") return;
    if (node.videoRenderer?.videoId) {
      const v = node.videoRenderer;
      videos.push({
        id: v.videoId,
        title: v.title?.runs?.map((r) => r.text).join("") ?? "",
        channel: v.ownerText?.runs?.[0]?.text ?? "",
      });
      return;
    }
    for (const value of Object.values(node)) walk(value);
  })(JSON.parse(match[1]));
  const nameKey = norm(game.name).slice(0, 8);
  const good = videos.filter((v) => /trailer/i.test(v.title) && norm(v.title).includes(nameKey));
  return good[0] ?? videos[0] ?? null;
}

const out = { asOf: source.asOf, sections: [] };
for (const section of source.sections) {
  const games = [];
  for (const game of section.games) {
    const slug = slugify(game.name);
    const override = overrides[game.name] ?? {};
    const appId = override.noSteam ? null : override.steamAppId ?? await cached(`steam-id-${game.name}`, () => findSteamApp(game));
    const details = appId ? await cached(`steam-app-${appId}`, () => steamDetails(appId)) : null;
    const images = { header: null, screenshots: [] };
    if (details) {
      try {
        await download(details.header_image, path.join(siteDir, "img", slug, "header.jpg"));
        images.header = `img/${slug}/header.jpg`;
      } catch (e) {
        console.warn(`  header failed: ${e.message}`);
      }
      for (const [i, shot] of (details.screenshots ?? []).slice(0, 4).entries()) {
        const file = `img/${slug}/shot-${i + 1}.jpg`;
        try {
          await download(shot.path_thumbnail, path.join(siteDir, file));
          images.screenshots.push({ thumb: file, full: shot.path_full });
        } catch (e) {
          console.warn(`  screenshot failed: ${e.message}`);
        }
      }
    } else if (override.images) {
      await download(override.images.header, path.join(siteDir, "img", slug, "header.jpg"));
      images.header = `img/${slug}/header.jpg`;
      for (const [i, url] of override.images.screenshots.entries()) {
        const file = `img/${slug}/shot-${i + 1}.jpg`;
        await download(url, path.join(siteDir, file));
        images.screenshots.push({ thumb: file, full: url });
      }
    }
    const trailer = override.youtube ?? await cached(`yt-${game.name}`, () => youtubeTrailer(game));
    games.push({
      ...game,
      slug,
      summary: override.summary ?? (details?.short_description ? decodeEntities(details.short_description) : game.blurb),
      steamAppId: appId,
      steamUrl: appId ? `https://store.steampowered.com/app/${appId}/` : null,
      website: override.website ?? (details?.website || null),
      platforms: details?.platforms,
      genres: details?.genres?.map((g) => g.description) ?? [],
      images,
      trailer,
    });
    console.log(`${game.name}: steam=${appId} (${details?.name ?? "-"}) shots=${images.screenshots.length} yt=${trailer?.id} "${trailer?.title}" [${trailer?.channel}]`);
    await sleep(700);
  }
  out.sections.push({ ...section, games });
}

function decodeEntities(s) {
  return s.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">");
}

await writeFile(path.join(siteDir, "games.json"), JSON.stringify(out, null, 2) + "\n");
console.log("wrote site/games.json");
