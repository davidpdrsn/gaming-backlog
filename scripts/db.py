"""The games database, games.db in DATA_DIR, shared by serve.py and games.py.

`games` holds what we know about a game. A game is on my list when it has a
row in `list_entries`, and in the inspiration set when it has a row in
`inspiration`. A game in neither is deleted, together with its images.
`not_interested` holds the inspiration games I said no to, which the
inspiration page hides. It is its own table so that `seed` leaves it alone.

`prices` holds the newest Steam, PlayStation Store and Nintendo eShop price of
the games in PRICED_STATES, which `games.py prices` checks.
"""

import datetime
import json
import os
import pathlib
import shutil
import sqlite3

# The code: scripts/, site/ and data/inspiration.json. In the Nix package it
# is in the store, so nothing writes here.
ROOT = pathlib.Path(__file__).resolve().parent.parent
# The database, the downloaded images and the lookup cache. The site runs as
# the tailnet site "games", from this directory, and games.py in a checkout
# uses the same one.
DATA_DIR = pathlib.Path(os.environ.get("GAMES_DATA") or pathlib.Path.home() / ".local/share/games")
DB_PATH = DATA_DIR / "games.db"
IMG_DIR = DATA_DIR / "img"

STATES = ("backlog", "next", "playing", "played", "dropped")
PLATFORMS = ("pc", "mac", "ps5", "switch2")
PRICED_STATES = ("backlog", "next")
STORES = ("steam", "ps", "eshop")
JSON_COLUMNS = {"genres", "platforms", "trailer", "images", "tga"}

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS games (
  id INTEGER PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  team TEXT,
  publisher TEXT,
  team_note TEXT,
  released TEXT,
  summary TEXT,
  genres TEXT NOT NULL DEFAULT '[]',
  platforms TEXT NOT NULL DEFAULT '[]',
  mc INTEGER,
  mc_reviews INTEGER,
  mc_slug TEXT,
  oc INTEGER,
  oc_reviews INTEGER,
  oc_recommend INTEGER,
  oc_path TEXT,
  steam_app_id INTEGER,
  ps_product TEXT,
  website TEXT,
  trailer TEXT,
  images TEXT NOT NULL DEFAULT '{{"header": null, "screenshots": []}}'
);
CREATE TABLE IF NOT EXISTS list_entries (
  game_id INTEGER PRIMARY KEY REFERENCES games(id) ON DELETE CASCADE,
  state TEXT NOT NULL CHECK (state IN ({", ".join(f"'{s}'" for s in STATES)})),
  added_at TEXT NOT NULL,
  state_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inspiration_sections (
  id TEXT PRIMARY KEY,
  position INTEGER NOT NULL,
  title TEXT NOT NULL,
  intro TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inspiration (
  game_id INTEGER PRIMARY KEY REFERENCES games(id) ON DELETE CASCADE,
  section_id TEXT NOT NULL REFERENCES inspiration_sections(id),
  position INTEGER NOT NULL,
  blurb TEXT,
  caveat TEXT,
  pick INTEGER NOT NULL DEFAULT 0,
  tga TEXT NOT NULL DEFAULT '[]',
  added TEXT
);
CREATE TABLE IF NOT EXISTS not_interested (
  game_id INTEGER PRIMARY KEY REFERENCES games(id) ON DELETE CASCADE,
  at TEXT NOT NULL
);
"""

# Amounts are in cents or øre. A game is on sale when price < base.
PRICES = f"""CREATE TABLE IF NOT EXISTS prices (
  game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
  store TEXT NOT NULL CHECK (store IN ({", ".join(f"'{s}'" for s in STORES)})),
  currency TEXT NOT NULL,
  base INTEGER NOT NULL,
  price INTEGER NOT NULL,
  sale_ends TEXT,
  checked_at TEXT NOT NULL,
  PRIMARY KEY (game_id, store)
);
"""

# Columns added after the first databases were made, by table.
# eshop_nsuid is the Nintendo eShop id the price API takes, and eshop_url the
# game's page on nintendo.com, which the id alone doesn't give. `added` is the
# date a game joined the inspiration set, which the page sorts by, and `why`
# says why `games.py suggest` picked it, such as the sites that praised it.
ADDED_COLUMNS = {
    "games": {"ps_product": "TEXT", "eshop_nsuid": "TEXT", "eshop_url": "TEXT"},
    "inspiration": {"added": "TEXT", "why": "TEXT"},
}


class NotFound(Exception):
    pass


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA + PRICES)
    for table, columns in ADDED_COLUMNS.items():
        have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
    migrate_prices(conn)
    return conn


def migrate_prices(conn):
    """Rebuild `prices` when STORES gained a store, since its CHECK lists them.

    It keeps the rows, so the next check still knows which sales are new."""
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'prices'").fetchone()["sql"]
    if all(f"'{s}'" in sql for s in STORES):
        return
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("ALTER TABLE prices RENAME TO prices_old")
    conn.execute(PRICES)
    conn.execute("INSERT INTO prices SELECT * FROM prices_old")
    conn.execute("DROP TABLE prices_old")
    conn.commit()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def game_id(conn, slug):
    row = conn.execute("SELECT id FROM games WHERE slug = ?", (slug,)).fetchone()
    if row is None:
        raise NotFound(slug)
    return row["id"]


def set_state(conn, slug, state):
    """Put a game on my list in `state`, or move it to `state`.

    Wanting to play it undoes saying I'm not interested in it."""
    if state not in STATES:
        raise ValueError(f"unknown state {state!r}, expected one of {', '.join(STATES)}")
    gid = game_id(conn, slug)
    t = now()
    conn.execute("DELETE FROM not_interested WHERE game_id = ?", (gid,))
    conn.execute(
        """INSERT INTO list_entries (game_id, state, added_at, state_at) VALUES (?, ?, ?, ?)
           ON CONFLICT (game_id) DO UPDATE SET state = excluded.state, state_at = excluded.state_at
           WHERE list_entries.state != excluded.state""",
        (gid, state, t, t),
    )
    conn.commit()


def set_not_interested(conn, slug, value):
    """Mark an inspiration game as not interesting to me, or undo that."""
    gid = game_id(conn, slug)
    if value:
        conn.execute("INSERT OR IGNORE INTO not_interested (game_id, at) VALUES (?, ?)", (gid, now()))
    else:
        conn.execute("DELETE FROM not_interested WHERE game_id = ?", (gid,))
    conn.commit()


def remove_from_list(conn, slug):
    """Take a game off my list. Returns True if that deleted the game itself."""
    gid = game_id(conn, slug)
    conn.execute("DELETE FROM list_entries WHERE game_id = ?", (gid,))
    deleted = conn.execute(
        "DELETE FROM games WHERE id = ? AND id NOT IN (SELECT game_id FROM inspiration)", (gid,)
    ).rowcount
    conn.commit()
    if deleted:
        shutil.rmtree(IMG_DIR / slug, ignore_errors=True)
    return bool(deleted)


def _camel(name):
    head, *rest = name.split("_")
    return head + "".join(part.capitalize() for part in rest)


def _row(row, prefix=""):
    out = {}
    for key in row.keys():
        if not key.startswith(prefix):
            continue
        name = key[len(prefix):]
        value = row[key]
        if name in JSON_COLUMNS and value is not None:
            value = json.loads(value)
        out[_camel(name)] = value
    return out


def snapshot(conn):
    """Everything the site shows, as one JSON-ready dict."""
    sections = [_row(r) for r in conn.execute("SELECT * FROM inspiration_sections ORDER BY position")]
    rows = conn.execute(
        """SELECT g.*,
                  l.state AS l_state, l.added_at AS l_added_at, l.state_at AS l_state_at,
                  i.section_id AS i_section, i.position AS i_position, i.blurb AS i_blurb,
                  i.caveat AS i_caveat, i.pick AS i_pick, i.tga AS i_tga, i.added AS i_added, i.why AS i_why,
                  n.game_id IS NOT NULL AS n_not_interested
           FROM games g
           LEFT JOIN list_entries l ON l.game_id = g.id
           LEFT JOIN inspiration i ON i.game_id = g.id
           LEFT JOIN not_interested n ON n.game_id = g.id
           ORDER BY g.name COLLATE NOCASE"""
    )
    prices = {}
    for p in conn.execute(
        f"""SELECT p.* FROM prices p JOIN list_entries l ON l.game_id = p.game_id
            WHERE l.state IN ({", ".join("?" for _ in PRICED_STATES)}) ORDER BY p.store""",
        PRICED_STATES,
    ):
        prices.setdefault(p["game_id"], []).append({k: v for k, v in _row(p).items() if k != "gameId"})
    games = []
    for r in rows:
        game = {_camel(k): (json.loads(r[k]) if k in JSON_COLUMNS and r[k] else r[k])
                for k in r.keys() if not k.startswith(("l_", "i_", "n_"))}
        game["notInterested"] = bool(r["n_not_interested"])
        game["list"] = _row(r, "l_") if r["l_state"] else None
        game["prices"] = prices.get(r["id"], [])
        if r["i_section"]:
            game["inspiration"] = _row(r, "i_")
            game["inspiration"]["pick"] = bool(game["inspiration"]["pick"])
        else:
            game["inspiration"] = None
        games.append(game)
    return {"sections": sections, "games": games}
