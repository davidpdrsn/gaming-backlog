#!/usr/bin/env python3
"""Manage the games database, data/games.db. AGENTS.md describes how to add a game.

  games.py add NAME [--mc SLUG] [--steam ID | --no-steam] [--trailer YOUTUBE_ID] [--state STATE]
      Look the game up on Metacritic, Steam and YouTube, download its images
      and put it on my list. Prints what it found.
  games.py set SLUG KEY=VALUE...
      Change fields, such as oc=88 or team_note="Solo developer". JSON
      columns (genres, platforms, trailer, images) take JSON. state=next
      changes the list state.
  games.py remove SLUG
      Take a game off my list. A game outside the inspiration set is deleted.
  games.py show SLUG
  games.py seed
      Load data/inspiration.json into the database. Leaves my list alone.
"""

import argparse
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import db

CACHE_DIR = db.ROOT / "data/cache"
STEAM_HEADERS = {
    "Accept-Language": "en-US",
    "Cookie": "birthtime=0; lastagecheckage=1-0-1990; mature_content=1; wants_mature_content=1",
}
BROWSER_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US"}
# Metacritic platform names, mapped to the platforms I play on. PS4 and
# Switch games count for PS5 and Switch 2 because those consoles run them.
MC_PLATFORMS = {
    "PC": "pc",
    "Macintosh": "mac",
    "PlayStation 5": "ps5",
    "PlayStation 4": "ps5",
    "Nintendo Switch 2": "switch2",
    "Nintendo Switch": "switch2",
}


def log(*args):
    print(*args, file=sys.stderr)


def slugify(s):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def norm(s):
    return slugify(s).replace("-", "")


def fetch(url, headers=None, tries=4):
    error = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers or BROWSER_HEADERS)
            with urllib.request.urlopen(req, timeout=30) as res:
                return res.read()
        except urllib.error.HTTPError as e:
            error = e
            if e.code in (400, 401, 403, 404):
                break
        except OSError as e:
            error = e
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {error}")


def fetch_json(url, headers=None, tries=4):
    return json.loads(fetch(url, headers, tries))


def cached(key, fn):
    file = CACHE_DIR / f"{slugify(key)}.json"
    if file.exists():
        return json.loads(file.read_text())
    value = fn()
    if value is not None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(value))
    return value


def download(url, path):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(fetch(url, STEAM_HEADERS))


# Metacritic


def mc_search(name):
    q = urllib.parse.quote(name)
    data = fetch_json(
        f"https://backend.metacritic.com/finder/metacritic/search/{q}/web"
        "?offset=0&limit=8&mcoTypeId=13&componentName=search-tabs"
        "&componentDisplayName=Search+Page+Tab+Group&componentType=FilterConfig"
    )
    return data["data"]["items"]


def mc_product(slug):
    data = fetch_json(
        f"https://backend.metacritic.com/games/metacritic/{slug}/web"
        "?componentName=product&componentType=Product"
    )
    return data["data"]["item"]


def mc_companies(item, kind):
    names = [c["name"] for c in (item.get("production") or {}).get("companies", []) if c["typeName"] == kind]
    return " & ".join(dict.fromkeys(names)) or None


# Steam


def steam_search(name):
    q = urllib.parse.quote(name)
    items = fetch_json(f"https://store.steampowered.com/api/storesearch/?term={q}&cc=us&l=en", STEAM_HEADERS)
    items = [i for i in items.get("items", []) if not re.search(r"demo|soundtrack|prologue", i["name"], re.I)]
    log("steam candidates:", ", ".join(f"{i['name']} ({i['id']})" for i in items[:5]) or "none")
    exact = [i for i in items if norm(i["name"]) == norm(name)]
    return (exact or items or [{"id": None}])[0]["id"]


def steam_details(app_id):
    def get():
        data = fetch_json(f"https://store.steampowered.com/api/appdetails?appids={app_id}&cc=us&l=en", STEAM_HEADERS)
        entry = data.get(str(app_id), {})
        return entry.get("data") if entry.get("success") else None

    return cached(f"steam-app-{app_id}", get)


# YouTube


def youtube_info(video_id):
    """Title and channel of a video, or None when it can't be embedded."""
    url = urllib.parse.quote(f"https://www.youtube.com/watch?v={video_id}")
    try:
        data = fetch_json(f"https://www.youtube.com/oembed?format=json&url={url}", tries=2)
    except RuntimeError:
        return None
    return {"id": video_id, "title": data["title"], "channel": data["author_name"]}


def youtube_search(query):
    q = urllib.parse.quote(query)
    page = fetch(
        f"https://www.youtube.com/results?search_query={q}",
        {**BROWSER_HEADERS, "Cookie": "CONSENT=YES+1; SOCS=CAI"},
    ).decode()
    match = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    if not match:
        return []
    videos = []

    def walk(node):
        if isinstance(node, dict):
            v = node.get("videoRenderer")
            if v and v.get("videoId"):
                videos.append({
                    "id": v["videoId"],
                    "title": "".join(r["text"] for r in v.get("title", {}).get("runs", [])),
                    "channel": (v.get("ownerText", {}).get("runs") or [{}])[0].get("text", ""),
                })
                return
            node = node.values()
        if isinstance(node, (list, type({}.values()))):
            for child in node:
                walk(child)

    walk(json.loads(match.group(1)))
    return videos


def find_trailer(name):
    videos = youtube_search(f"{name} trailer")
    key = norm(name)[:8]
    matching = [v for v in videos if "trailer" in v["title"].lower() and key in norm(v["title"])]
    matching.sort(key=lambda v: "launch" not in v["title"].lower())
    log("youtube candidates:", "; ".join(f"{v['id']} {v['title']} [{v['channel']}]" for v in videos[:5]))
    for video in matching + videos:
        info = youtube_info(video["id"])
        if info:
            return info
    log("WARNING: found no trailer that can be embedded. Set one with: games.py set SLUG trailer=...")
    return None


# Building a game


def platforms_of(mc_item, steam):
    found = set()
    for p in (mc_item or {}).get("platforms", []):
        if p["name"] in MC_PLATFORMS:
            found.add(MC_PLATFORMS[p["name"]])
    if steam:
        if steam["platforms"].get("windows"):
            found.add("pc")
        if steam["platforms"].get("mac"):
            found.add("mac")
    return [p for p in db.PLATFORMS if p in found]


def save_images(slug, steam, header_url=None, screenshot_urls=()):
    """Downloads images to site/img/<slug>/ and returns the `images` column."""
    images = {"header": None, "screenshots": []}
    if steam:
        header_url = steam["header_image"]
        shots = [(s["path_thumbnail"], s["path_full"]) for s in steam.get("screenshots", [])[:4]]
    else:
        shots = [(url, url) for url in screenshot_urls]
    if header_url:
        download(header_url, db.IMG_DIR / slug / "header.jpg")
        images["header"] = f"img/{slug}/header.jpg"
    for i, (thumb, full) in enumerate(shots, 1):
        download(thumb, db.IMG_DIR / slug / f"shot-{i}.jpg")
        images["screenshots"].append({"thumb": f"img/{slug}/shot-{i}.jpg", "full": full})
    return images


def steam_fields(steam):
    if not steam:
        return {}
    return {
        "summary": html.unescape(steam.get("short_description") or "") or None,
        "genres": [g["description"] for g in steam.get("genres", [])],
        "website": steam.get("website") or None,
    }


def upsert_game(conn, fields):
    fields = {k: json.dumps(v) if k in db.JSON_COLUMNS else v for k, v in fields.items()}
    cols = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    updates = ", ".join(f"{c} = excluded.{c}" for c in fields if c != "slug")
    conn.execute(
        f"INSERT INTO games ({cols}) VALUES ({marks}) ON CONFLICT (slug) DO UPDATE SET {updates}",
        list(fields.values()),
    )
    return db.game_id(conn, fields["slug"])


def cmd_add(args):
    conn = db.connect()

    if args.mc:
        mc = mc_product(args.mc)
    else:
        hits = mc_search(args.name)
        log("metacritic candidates:", ", ".join(f"{h['title']} ({h['slug']}, {h.get('premiereYear')})" for h in hits[:5]) or "none")
        exact = [h for h in hits if norm(h["title"]) == norm(args.name)]
        mc = mc_product((exact or hits)[0]["slug"]) if hits else None
    name = mc["title"] if mc else args.name
    slug = slugify(name)

    if conn.execute("SELECT 1 FROM games WHERE slug = ?", (slug,)).fetchone():
        log(f"{name} is already in the database, so only its list state changes")
        db.set_state(conn, slug, args.state)
        print(json.dumps(show(conn, slug), indent=2, ensure_ascii=False))
        return

    app_id = None if args.no_steam else args.steam or steam_search(name)
    steam = steam_details(app_id) if app_id else None
    trailer = youtube_info(args.trailer) if args.trailer else find_trailer(name)
    if args.trailer and not trailer:
        sys.exit(f"YouTube video {args.trailer} doesn't exist or can't be embedded")

    score = (mc or {}).get("criticScoreSummary") or {}
    header = None
    if not steam and trailer:
        header = f"https://i.ytimg.com/vi/{trailer['id']}/maxresdefault.jpg"
    team = mc_companies(mc, "Developer") if mc else None
    publisher = mc_companies(mc, "Publisher") if mc else None
    if steam:
        team = team or " & ".join(steam.get("developers", [])) or None
        publisher = publisher or " & ".join(steam.get("publishers", [])) or None
    fields = {
        "slug": slug,
        "name": name,
        "team": team,
        "publisher": publisher if publisher != team else None,
        "released": (mc or {}).get("releaseDate"),
        "summary": (mc or {}).get("description"),
        "genres": [g["name"] for g in (mc or {}).get("genres", [])],
        "platforms": platforms_of(mc, steam),
        "mc": score.get("score"),
        "mc_reviews": score.get("reviewCount") or None,
        "mc_slug": (mc or {}).get("slug"),
        "steam_app_id": app_id,
        "website": ((mc or {}).get("production") or {}).get("officialSite"),
        "trailer": trailer,
        **{k: v for k, v in steam_fields(steam).items() if v},
        "images": save_images(slug, steam, header),
    }
    upsert_game(conn, fields)
    db.set_state(conn, slug, args.state)
    print(json.dumps(show(conn, slug), indent=2, ensure_ascii=False))


def parse_value(key, raw):
    if raw == "null":
        return None
    if key in db.JSON_COLUMNS:
        return json.loads(raw)
    if key in {"mc", "mc_reviews", "oc", "oc_reviews", "oc_recommend", "steam_app_id"}:
        return int(raw)
    return raw


def cmd_set(args):
    conn = db.connect()
    gid = db.game_id(conn, args.slug)
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(games)")} - {"id", "slug"}
    for pair in args.pairs:
        key, _, raw = pair.partition("=")
        if key == "state":
            db.set_state(conn, args.slug, raw)
            continue
        if key not in columns:
            sys.exit(f"unknown field {key!r}, expected state or one of {', '.join(sorted(columns))}")
        value = parse_value(key, raw)
        if key in db.JSON_COLUMNS:
            value = json.dumps(value)
        conn.execute(f"UPDATE games SET {key} = ? WHERE id = ?", (value, gid))
    conn.commit()
    print(json.dumps(show(conn, args.slug), indent=2, ensure_ascii=False))


def cmd_remove(args):
    conn = db.connect()
    deleted = db.remove_from_list(conn, args.slug)
    print(f"deleted {args.slug}" if deleted else f"took {args.slug} off the list, it stays in the inspiration set")


def show(conn, slug):
    return next(g for g in db.snapshot(conn)["games"] if g["slug"] == slug)


def cmd_show(args):
    conn = db.connect()
    db.game_id(conn, args.slug)
    print(json.dumps(show(conn, args.slug), indent=2, ensure_ascii=False))


def cmd_seed(args):
    conn = db.connect()
    source = json.loads((db.ROOT / "data/inspiration.json").read_text())
    for position, section in enumerate(source["sections"]):
        conn.execute(
            "INSERT OR REPLACE INTO inspiration_sections (id, position, title, intro) VALUES (?, ?, ?, ?)",
            (section["id"], position, section["title"], section["intro"]),
        )
        for game_position, g in enumerate(section["games"]):
            slug = slugify(g["name"])
            steam = steam_details(g["steamAppId"]) if g["steamAppId"] else None
            mc = cached(f"mc-{g['mcSlug']}", lambda: mc_product(g["mcSlug"])) if g.get("mcSlug") else None
            images = g.get("images") or {}
            fields = {
                "slug": slug,
                "name": g["name"],
                "team": g["team"],
                "publisher": g["publisher"] if g["publisher"] not in (g["team"], "Self-published") else None,
                "team_note": g.get("teamNote"),
                "released": g["released"],
                "summary": g.get("blurb"),
                "genres": [],
                "platforms": platforms_of(mc, steam),
                "mc": g.get("mc"),
                "mc_reviews": g.get("mcReviews"),
                "mc_slug": g.get("mcSlug"),
                "oc": g.get("oc"),
                "oc_reviews": g.get("ocReviews"),
                "oc_recommend": g.get("ocRecommend"),
                "oc_path": g.get("ocPath"),
                "steam_app_id": g["steamAppId"],
                "website": None,
                "trailer": g["trailer"],
                **{k: v for k, v in steam_fields(steam).items() if v},
                "images": save_images(slug, steam, images.get("header"), images.get("screenshots", [])),
            }
            if g.get("summary"):
                fields["summary"] = g["summary"]
            gid = upsert_game(conn, fields)
            conn.execute(
                """INSERT OR REPLACE INTO inspiration (game_id, section_id, position, blurb, caveat, pick, tga)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (gid, section["id"], game_position, g.get("blurb"), g.get("caveat"),
                 int(bool(g.get("pick"))), json.dumps(g.get("tga", []))),
            )
            log(f"{g['name']}: {', '.join(fields['platforms']) or 'no platforms'}")
    conn.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)

    add = sub.add_parser("add")
    add.add_argument("name")
    add.add_argument("--mc", help="Metacritic slug, when the search picks the wrong game")
    steam = add.add_mutually_exclusive_group()
    steam.add_argument("--steam", type=int, help="Steam app id, when the search picks the wrong game")
    steam.add_argument("--no-steam", action="store_true", help="the game isn't on Steam")
    add.add_argument("--trailer", help="YouTube video id, instead of searching")
    add.add_argument("--state", default="backlog", choices=db.STATES)
    add.set_defaults(fn=cmd_add)

    set_ = sub.add_parser("set")
    set_.add_argument("slug")
    set_.add_argument("pairs", nargs="+", metavar="KEY=VALUE")
    set_.set_defaults(fn=cmd_set)

    for name, fn in (("remove", cmd_remove), ("show", cmd_show)):
        p = sub.add_parser(name)
        p.add_argument("slug")
        p.set_defaults(fn=fn)

    sub.add_parser("seed").set_defaults(fn=cmd_seed)

    args = parser.parse_args()
    try:
        args.fn(args)
    except db.NotFound as e:
        sys.exit(f"no game with slug {e}")


if __name__ == "__main__":
    main()
