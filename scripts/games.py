#!/usr/bin/env python3
"""Manage the games database, games.db in db.DATA_DIR. AGENTS.md describes how to add a game.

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
  games.py suggest NAME --why TEXT [--team-note TEXT] [--oc N --oc-reviews N --oc-recommend N --oc-path PATH]
                   [--mc SLUG] [--steam ID | --no-steam] [--trailer YOUTUBE_ID] [--dry-run]
      Look the game up like add does and put it in the inspiration set, in the
      "From gaming sites" section of data/inspiration.json and the database.
      Refuses a game that's already on the list or in the set.
  games.py prices [--notify]
      Check the Steam, PlayStation Store and Nintendo eShop prices of the games
      in backlog and next, and print the sales that started since the last
      check. --notify also fires the agent app's games-on-sale event when there
      are any.
"""

import argparse
import datetime
import decimal
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import db

CACHE_DIR = db.DATA_DIR / "cache"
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


# Prices. Steam has no Danish kroner, so its prices are in euros. The
# PlayStation Store's are in kroner.

PS_STORE = "https://store.playstation.com/en-dk"
PS_HEADERS = {**BROWSER_HEADERS, "Content-Type": "application/json", "x-psn-store-locale-override": "en-DK"}
# The persisted query behind the store's own search page. If the store changes
# it, the search fails and ps_product has to be set by hand.
PS_SEARCH_HASH = "4df6284f982e57bec70f23c77e2c219dc792eb19af7fb3d3a81767aa3f1958aa"
# Nintendo's European game search, and the eShop price API, which takes up to
# 50 ids. Prices are for the Danish eShop.
ESHOP_SEARCH = "https://searching.nintendo-europe.com/en/select"
ESHOP_PRICES = "https://api.ec.nintendo.com/v1/price"
# A watch on SALE_EVENT messages the chat about sales.
SALE_EVENT = "games-on-sale"


def of_type(value, typename):
    """Every dict in a GraphQL response with the given __typename."""
    if isinstance(value, dict):
        if value.get("__typename") == typename:
            yield value
        for v in value.values():
            yield from of_type(v, typename)
    elif isinstance(value, list):
        for v in value:
            yield from of_type(v, typename)


def ps_search(name):
    """The PlayStation Store product of the game called exactly `name`, or None.

    It takes only exact names, since `prices` runs it without anyone checking."""
    variables = {"countryCode": "DK", "languageCode": "en", "nextCursor": "", "pageOffset": 0,
                 "pageSize": 24, "searchTerm": name}
    query = urllib.parse.urlencode({
        "operationName": "getSearchResults",
        "variables": json.dumps(variables),
        "extensions": json.dumps({"persistedQuery": {"version": 1, "sha256Hash": PS_SEARCH_HASH}}),
    })
    data = fetch_json(f"https://web.np.playstation.com/api/graphql/v1/op?{query}", PS_HEADERS)
    games = [p for p in of_type(data, "Product") if p.get("storeDisplayClassification") == "FULL_GAME"]
    log(f"playstation candidates for {name}:", ", ".join(f"{p['name']} ({p['id']})" for p in games[:5]) or "none")
    exact = [p for p in games if norm(p["name"]) == norm(name)]
    exact.sort(key=lambda p: "PS5" not in p.get("platforms", []))
    return exact[0]["id"] if exact else None


def ps_price(product_id):
    """The price anyone pays for the product, leaving out PS Plus offers."""
    page = fetch(f"{PS_STORE}/product/{product_id}").decode()
    cache = {}
    for m in re.finditer(r'<script id="env:[^"]+" type="application/json">(.*?)</script>', page, re.S):
        for key, value in (json.loads(m.group(1)).get("cache") or {}).items():
            cache.setdefault(key, {}).update(value)
    if f"Product:{product_id}" not in cache:
        raise RuntimeError(f"the PlayStation Store page of {product_id} has no product data")
    # The product's buy buttons, keyed by their SKU, which is the product id
    # with a suffix. Other editions on the page have other product ids.
    offers = [v.get("price") for k, v in cache.items() if k.startswith("GameCTA:") and f":{product_id}-" in k]
    offers = [
        o for o in offers
        if o and o["applicability"] == "APPLICABLE" and o["serviceBranding"] == ["NONE"]
        and not o["isTiedToSubscription"] and o["basePriceValue"] > 0
    ]
    if not offers:
        return None
    o = min(offers, key=lambda o: o["discountedValue"])
    on_sale = o["discountedValue"] < o["basePriceValue"]
    ends = None
    if on_sale and o.get("endTime"):
        ends = datetime.datetime.fromtimestamp(int(o["endTime"]) / 1000, datetime.timezone.utc).isoformat(timespec="seconds")
    return {"currency": o["currencyCode"], "base": o["basePriceValue"], "price": o["discountedValue"], "sale_ends": ends}


def eshop_search(name):
    """The Nintendo eShop id and page of the game called exactly `name`, or None.

    It takes only exact names, like ps_search, and prefers the Switch 2 version."""
    query = urllib.parse.urlencode({"q": name, "fq": "type:GAME", "rows": 24, "wt": "json",
                                    "fl": "title,nsuid_txt,system_names_txt,url"})
    docs = fetch_json(f"{ESHOP_SEARCH}?{query}")["response"]["docs"]
    games = [d for d in docs if d.get("nsuid_txt")]
    log(f"eshop candidates for {name}:", ", ".join(f"{d['title']} ({d['nsuid_txt'][0]})" for d in games[:5]) or "none")
    exact = [d for d in games if norm(d["title"]) == norm(name)]
    exact.sort(key=lambda d: "Nintendo Switch 2" not in d.get("system_names_txt", []))
    if not exact:
        return None
    return {"nsuid": exact[0]["nsuid_txt"][0], "url": f"https://www.nintendo.com{exact[0]['url']}"}


def eshop_prices(nsuids):
    """Prices by eShop id. A game you can't buy, such as an unreleased one, maps to None."""
    def amount(price):
        return int(decimal.Decimal(price["raw_value"]) * 100)

    prices = {}
    for start in range(0, len(nsuids), 50):
        ids = ",".join(nsuids[start:start + 50])
        for p in fetch_json(f"{ESHOP_PRICES}?country=DK&lang=en&ids={ids}")["prices"]:
            regular, discount = p.get("regular_price"), p.get("discount_price")
            if p["sales_status"] != "onsale" or not regular:
                prices[str(p["title_id"])] = None
                continue
            prices[str(p["title_id"])] = {
                "currency": regular["currency"],
                "base": amount(regular),
                "price": amount(discount or regular),
                "sale_ends": discount and discount.get("end_datetime", "").replace("Z", "+00:00") or None,
            }
    return {n: prices.get(n) for n in nsuids}


def steam_prices(app_ids):
    """Prices by app id. A game with no price, such as an unreleased one, maps to None."""
    if not app_ids:
        return {}
    ids = ",".join(str(i) for i in app_ids)
    data = fetch_json(f"https://store.steampowered.com/api/appdetails?appids={ids}&cc=dk&filters=price_overview", STEAM_HEADERS)
    prices = {}
    for app_id in app_ids:
        entry = data.get(str(app_id)) or {}
        po = (entry.get("data") or {}).get("price_overview") if entry.get("success") else None
        prices[app_id] = po and {"currency": po["currency"], "base": po["initial"], "price": po["final"], "sale_ends": None}
    return prices


def check_prices(conn, slug=None):
    """Store the newest prices of the games in PRICED_STATES, or only of `slug`.

    Returns the sales that are new: on sale now, and cheaper than at the last check."""
    rows = conn.execute(
        f"""SELECT g.id, g.slug, g.name, g.platforms, g.steam_app_id, g.ps_product, g.eshop_nsuid, g.eshop_url
            FROM games g JOIN list_entries l ON l.game_id = g.id
            WHERE l.state IN ({", ".join("?" for _ in db.PRICED_STATES)}) AND (? IS NULL OR g.slug = ?)""",
        (*db.PRICED_STATES, slug, slug),
    ).fetchall()
    try:
        steam = steam_prices([r["steam_app_id"] for r in rows if r["steam_app_id"]])
    except RuntimeError as e:
        log(f"skipping Steam: {e}")
        steam = None

    # Look up the eShop page of Switch games first, so one request prices them all.
    eshop_games = {}
    for r in rows:
        eshop = r["eshop_nsuid"] and {"nsuid": r["eshop_nsuid"], "url": r["eshop_url"]}
        if not eshop and "switch2" in json.loads(r["platforms"]):
            try:
                eshop = eshop_search(r["name"])
            except RuntimeError as e:
                log(f"{r['name']}: Nintendo eShop search failed: {e}")
            if eshop:
                conn.execute("UPDATE games SET eshop_nsuid = ?, eshop_url = ? WHERE id = ?",
                             (eshop["nsuid"], eshop["url"], r["id"]))
        if eshop:
            eshop_games[r["id"]] = eshop
    try:
        eshop = eshop_prices([e["nsuid"] for e in eshop_games.values()]) if eshop_games else {}
    except RuntimeError as e:
        log(f"skipping Nintendo eShop: {e}")
        eshop = None

    sales = []
    for r in rows:
        ps_product = r["ps_product"]
        if not ps_product and "ps5" in json.loads(r["platforms"]):
            try:
                ps_product = ps_search(r["name"])
            except RuntimeError as e:
                log(f"{r['name']}: PlayStation Store search failed: {e}")
            if ps_product:
                conn.execute("UPDATE games SET ps_product = ? WHERE id = ?", (ps_product, r["id"]))

        checks = []
        if r["steam_app_id"] and steam is not None:
            checks.append(("steam", lambda: steam[r["steam_app_id"]], f"https://store.steampowered.com/app/{r['steam_app_id']}/"))
        if ps_product:
            checks.append(("ps", lambda: ps_price(ps_product), f"{PS_STORE}/product/{ps_product}"))
        if r["id"] in eshop_games and eshop is not None:
            game = eshop_games[r["id"]]
            checks.append(("eshop", lambda: eshop[game["nsuid"]], game["url"]))
        for store, get, url in checks:
            try:
                price = get()
            except RuntimeError as e:
                log(f"{r['name']}: {store} price check failed: {e}")
                continue
            old = conn.execute("SELECT price FROM prices WHERE game_id = ? AND store = ?", (r["id"], store)).fetchone()
            if price is None:
                conn.execute("DELETE FROM prices WHERE game_id = ? AND store = ?", (r["id"], store))
                continue
            conn.execute(
                """INSERT OR REPLACE INTO prices (game_id, store, currency, base, price, sale_ends, checked_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (r["id"], store, price["currency"], price["base"], price["price"], price["sale_ends"], db.now()),
            )
            if price["price"] < price["base"] and (old is None or price["price"] < old["price"]):
                sales.append({"name": r["name"], "slug": r["slug"], "store": store, "url": url,
                              "discount": round(100 * (price["base"] - price["price"]) / price["base"]), **price})
        conn.commit()
    return sales


def cmd_prices(args):
    conn = db.connect()
    sales = check_prices(conn)
    print(json.dumps(sales, indent=2, ensure_ascii=False))
    if sales and args.notify:
        subprocess.run([agent_watch(), "fire", SALE_EVENT, json.dumps({"sales": sales})], check=True)


def agent_watch():
    """The agent app's watch CLI. The app puts it on the PATH of the processes
    its server runs, and it fires on that server. In David's own shell it isn't
    on PATH, so fall back to where the app installs it on this machine."""
    found = shutil.which("agent-watch")
    if found:
        return found
    if sys.platform == "darwin":
        path = pathlib.Path.home() / "Applications/Agent.app/Contents/MacOS/agent-watch"
    else:
        path = pathlib.Path.home() / ".local/bin/agent-watch"
    if not path.exists():
        sys.exit(f"agent-watch is not on PATH and not at {path}. Is the agent app installed?")
    return str(path)


def find_mc(args):
    """The Metacritic product for `add` and `suggest`: the --mc slug, or the
    search hit with the same name, or the first hit. None when there are none."""
    if args.mc:
        return mc_product(args.mc)
    hits = mc_search(args.name)
    log("metacritic candidates:", ", ".join(f"{h['title']} ({h['slug']}, {h.get('premiereYear')})" for h in hits[:5]) or "none")
    exact = [h for h in hits if norm(h["title"]) == norm(args.name)]
    return mc_product((exact or hits)[0]["slug"]) if hits else None


def look_up(args, mc, name):
    """Steam, the trailer, the studio and the publisher, as `add` and `suggest`
    take them from their options and the stores."""
    app_id = None if args.no_steam else args.steam or steam_search(name)
    steam = steam_details(app_id) if app_id else None
    trailer = youtube_info(args.trailer) if args.trailer else find_trailer(name)
    if args.trailer and not trailer:
        sys.exit(f"YouTube video {args.trailer} doesn't exist or can't be embedded")
    team = mc_companies(mc, "Developer") if mc else None
    publisher = mc_companies(mc, "Publisher") if mc else None
    if steam:
        team = team or " & ".join(steam.get("developers", [])) or None
        publisher = publisher or " & ".join(steam.get("publishers", [])) or None
    return app_id, steam, trailer, team, publisher if publisher != team else None


def cmd_add(args):
    conn = db.connect()
    mc = find_mc(args)
    name = mc["title"] if mc else args.name
    slug = slugify(name)

    if conn.execute("SELECT 1 FROM games WHERE slug = ?", (slug,)).fetchone():
        log(f"{name} is already in the database, so only its list state changes")
        db.set_state(conn, slug, args.state)
        print(json.dumps(show(conn, slug), indent=2, ensure_ascii=False))
        return

    app_id, steam, trailer, team, publisher = look_up(args, mc, name)
    score = (mc or {}).get("criticScoreSummary") or {}
    header = None
    if not steam and trailer:
        header = f"https://i.ytimg.com/vi/{trailer['id']}/maxresdefault.jpg"
    fields = {
        "slug": slug,
        "name": name,
        "team": team,
        "publisher": publisher,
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
    check_prices(conn, slug)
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


INSPIRATION = db.ROOT / "data/inspiration.json"


def cmd_seed(args):
    conn = db.connect()
    source = json.loads(INSPIRATION.read_text())
    for position, section in enumerate(source["sections"]):
        seed_section(conn, position, section)
        for game_position, g in enumerate(section["games"]):
            seed_game(conn, section, game_position, g)
    conn.commit()


def seed_section(conn, position, section):
    conn.execute(
        "INSERT OR REPLACE INTO inspiration_sections (id, position, title, intro) VALUES (?, ?, ?, ?)",
        (section["id"], position, section["title"], section["intro"]),
    )


def seed_game(conn, section, game_position, g):
    slug = slugify(g["name"])
    steam = steam_details(g["steamAppId"]) if g.get("steamAppId") else None
    mc = cached(f"mc-{g['mcSlug']}", lambda: mc_product(g["mcSlug"])) if g.get("mcSlug") else None
    images = g.get("images") or {}
    team, publisher = g.get("team"), g.get("publisher")
    fields = {
        "slug": slug,
        "name": g["name"],
        "team": team,
        "publisher": publisher if publisher not in (team, "Self-published") else None,
        "team_note": g.get("teamNote"),
        "released": g.get("released"),
        "summary": g.get("blurb"),
        "genres": [],
        # A game whose Metacritic page misses its ports lists its platforms.
        "platforms": g.get("platforms") or platforms_of(mc, steam),
        "mc": g.get("mc"),
        "mc_reviews": g.get("mcReviews"),
        "mc_slug": g.get("mcSlug"),
        "oc": g.get("oc"),
        "oc_reviews": g.get("ocReviews"),
        "oc_recommend": g.get("ocRecommend"),
        "oc_path": g.get("ocPath"),
        "steam_app_id": g.get("steamAppId"),
        "website": None,
        "trailer": g.get("trailer"),
        **{k: v for k, v in steam_fields(steam).items() if v},
        "images": save_images(slug, steam, images.get("header"), images.get("screenshots", [])),
    }
    if g.get("summary"):
        fields["summary"] = g["summary"]
    gid = upsert_game(conn, fields)
    conn.execute(
        """INSERT OR REPLACE INTO inspiration (game_id, section_id, position, blurb, caveat, pick, tga, added, why)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (gid, section["id"], game_position, g.get("blurb"), g.get("caveat"),
         int(bool(g.get("pick"))), json.dumps(g.get("tga", [])), g.get("added") or section["added"], g.get("why")),
    )
    log(f"{g['name']}: {', '.join(fields['platforms']) or 'no platforms'}")


# The section `suggest` adds to. Each game in it has its own `added` date.
NEWS_SECTION = {
    "id": "news",
    "title": "From gaming sites",
    "intro": "Popular, well reviewed indie games found on gaming sites such as IGN and Kotaku. A search runs twice a week and adds new ones.",
    "added": None,
    "games": [],
}


def cmd_suggest(args):
    """Add a game to the inspiration set: to the news section of
    data/inspiration.json, which stays the source of truth, and to the database."""
    conn = db.connect()
    source = json.loads(INSPIRATION.read_text())
    known = {slugify(g["name"]) for s in source["sections"] for g in s["games"]}
    known |= {r["slug"] for r in conn.execute("SELECT slug FROM games")}

    mc = find_mc(args)
    name = mc["title"] if mc else args.name
    if slugify(name) in known:
        sys.exit(f"{name} is already on the list or in the inspiration set")
    app_id, steam, trailer, team, publisher = look_up(args, mc, name)
    score = (mc or {}).get("criticScoreSummary") or {}
    entry = {
        "name": name,
        "team": team,
        "publisher": publisher,
        "teamNote": args.team_note,
        "mc": score.get("score"),
        "mcReviews": score.get("reviewCount") or None,
        "oc": args.oc,
        "ocReviews": args.oc_reviews,
        "ocRecommend": args.oc_recommend,
        "ocPath": args.oc_path,
        "released": (mc or {}).get("releaseDate"),
        "why": args.why,
        "mcSlug": (mc or {}).get("slug"),
        "steamAppId": app_id,
        "trailer": trailer,
        "added": datetime.date.today().isoformat(),
    }
    if not steam:
        # The card shows Steam's description, so without Steam it needs one.
        entry["summary"] = (mc or {}).get("description")
        if trailer:
            entry["images"] = {"header": f"https://i.ytimg.com/vi/{trailer['id']}/maxresdefault.jpg"}
    entry = {k: v for k, v in entry.items() if v is not None}
    if args.dry_run:
        print(json.dumps(entry, indent=2, ensure_ascii=False))
        return

    sections = source["sections"]
    section = next((s for s in sections if s["id"] == NEWS_SECTION["id"]), None)
    if section is None:
        section = {**NEWS_SECTION, "added": entry["added"], "games": []}
        sections.append(section)
    section["games"].append(entry)
    INSPIRATION.write_text(json.dumps(source, indent=2, ensure_ascii=False) + "\n")

    seed_section(conn, sections.index(section), section)
    seed_game(conn, section, len(section["games"]) - 1, entry)
    conn.commit()
    print(json.dumps(show(conn, slugify(name)), indent=2, ensure_ascii=False))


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

    suggest = sub.add_parser("suggest")
    suggest.add_argument("name")
    suggest.add_argument("--why", required=True, help="one or two sentences on why it's suggested, such as which sites praised it")
    suggest.add_argument("--team-note", help='a short line about the studio, such as "Solo developer"')
    suggest.add_argument("--oc", type=int, help="OpenCritic score")
    suggest.add_argument("--oc-reviews", type=int)
    suggest.add_argument("--oc-recommend", type=int, help="percent of critics who recommend it")
    suggest.add_argument("--oc-path", help="such as 20180/esoteric-ebb, from the OpenCritic URL")
    suggest.add_argument("--mc", help="Metacritic slug, when the search picks the wrong game")
    steam = suggest.add_mutually_exclusive_group()
    steam.add_argument("--steam", type=int, help="Steam app id, when the search picks the wrong game")
    steam.add_argument("--no-steam", action="store_true", help="the game isn't on Steam")
    suggest.add_argument("--trailer", help="YouTube video id, instead of searching")
    suggest.add_argument("--dry-run", action="store_true", help="print what it found without adding it")
    suggest.set_defaults(fn=cmd_suggest)

    prices = sub.add_parser("prices")
    prices.add_argument("--notify", action="store_true", help=f"fire the {SALE_EVENT} event when there are new sales")
    prices.set_defaults(fn=cmd_prices)

    args = parser.parse_args()
    try:
        args.fn(args)
    except db.NotFound as e:
        sys.exit(f"no game with slug {e}")


if __name__ == "__main__":
    main()
