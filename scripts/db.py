"""The games database, games.db in DATA_DIR, shared by serve.py and games.py.

`games` holds what we know about a game. A game is on my list when it has a
row in `list_entries`, and in the inspiration set when it has a row in
`inspiration`. A game in neither is deleted, together with its images.
`not_interested` holds the inspiration games I said no to, which the
inspiration page hides. It is its own table so that `seed` leaves it alone.
"""

import datetime
import json
import os
import pathlib
import re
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

STATES = ("playing", "next", "paused", "backlog", "played", "dropped")
# The states of a game I'm done with, which the Played tab shows. They have an
# `ended_on` date.
DONE_STATES = ("played", "dropped")
PLATFORMS = ("pc", "mac", "ps5", "switch2")
JSON_COLUMNS = {"genres", "platforms", "tags", "trailer", "images", "tga"}

# The genres the site shows, each with the Steam player tags that mean it. Most
# telling first: a game's first genre is the one the site groups it by. Steam's
# own genres are too coarse for that, since most games are "Indie" and
# "Adventure".
GENRES = {
    "Metroidvania": ["Metroidvania"],
    "Souls-like": ["Souls-like"],
    "Roguelike": ["Roguelike", "Roguelite", "Action Roguelike"],
    "Cards": ["Deckbuilding", "Card Battler", "Card Game"],
    "Detective": ["Detective", "Investigation"],
    "Visual novel": ["Visual Novel", "Interactive Fiction", "Choose Your Own Adventure", "Text-Based"],
    "Horror": ["Horror", "Psychological Horror", "Survival Horror"],
    "Shooter": ["Shooter", "FPS", "Boomer Shooter", "Arena Shooter", "Third-Person Shooter"],
    "Platformer": ["Platformer", "2D Platformer", "3D Platformer", "Precision Platformer", "Puzzle Platformer"],
    "Puzzle": ["Puzzle", "Logic", "Puzzle Platformer"],
    "Point & click": ["Point & Click"],
    "Management": ["Management", "Shop Keeper", "Job Simulator", "Time Management"],
    "Life sim": ["Life Sim", "Farming Sim"],
    "Strategy": ["Strategy", "Turn-Based Tactics", "Tactical", "RTS"],
    "RPG": ["RPG", "CRPG", "JRPG", "Action RPG", "Party-Based RPG", "Strategy RPG"],
    "Survival": ["Survival", "Open World Survival Craft"],
    "Hack and slash": ["Hack and Slash"],
    "Walking sim": ["Walking Simulator"],
    "Cozy": ["Cozy"],
    "Simulation": ["Simulation"],
    "Action": ["Action", "Action-Adventure"],
    "Adventure": ["Adventure"],
}
# Steam lists up to 20 tags, the most voted first. The later ones are noise.
TOP_TAGS = 10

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

# `position` orders the games in state next. `ended_on` is when I finished or
# dropped a game: a date, only a year, or NULL when I don't remember.
LIST_ENTRIES = f"""CREATE TABLE IF NOT EXISTS list_entries (
  game_id INTEGER PRIMARY KEY REFERENCES games(id) ON DELETE CASCADE,
  state TEXT NOT NULL CHECK (state IN ({", ".join(f"'{s}'" for s in STATES)})),
  added_at TEXT NOT NULL,
  state_at TEXT NOT NULL,
  position INTEGER,
  ended_on TEXT
);
"""

# Columns added after the first databases were made, by table.
# eshop_nsuid is the Nintendo eShop id from its search, and eshop_url the
# game's page on nintendo.com, which the id alone doesn't give. `added` is the
# date a game joined the inspiration set, which the page sorts by, and `why`
# says why `games.py suggest` picked it, such as the sites that praised it.
# `tags` are Steam's player tags, which `genres_of` turns into GENRES.
ADDED_COLUMNS = {
    "games": {"ps_product": "TEXT", "eshop_nsuid": "TEXT", "eshop_url": "TEXT", "tags": "TEXT"},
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
    conn.executescript(SCHEMA + LIST_ENTRIES)
    for table, columns in ADDED_COLUMNS.items():
        have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
    migrate_list(conn)
    return conn


def migrate_list(conn):
    """Rebuild `list_entries` when STATES gained a state, since its CHECK lists
    them, and drop the prices the site used to show."""
    conn.execute("DROP TABLE IF EXISTS prices")
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'list_entries'").fetchone()["sql"]
    if all(f"'{s}'" in sql for s in STATES):
        return
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("ALTER TABLE list_entries RENAME TO list_entries_old")
    conn.execute(LIST_ENTRIES)
    conn.execute(
        """INSERT INTO list_entries (game_id, state, added_at, state_at)
           SELECT game_id, state, added_at, state_at FROM list_entries_old"""
    )
    conn.execute("DROP TABLE list_entries_old")
    conn.commit()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def game_id(conn, slug):
    row = conn.execute("SELECT id FROM games WHERE slug = ?", (slug,)).fetchone()
    if row is None:
        raise NotFound(slug)
    return row["id"]


def check_state(state):
    if state not in STATES:
        raise ValueError(f"unknown state {state!r}, expected one of {', '.join(STATES)}")


def check_ended_on(value):
    """Refuses anything but a date, a year or None."""
    if value is None or (isinstance(value, str) and re.fullmatch(r"\d{4}", value)):
        return
    try:
        datetime.datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError):
        raise ValueError(f"{value!r} is not a date such as 2026-12-23 or a year") from None


def set_state(conn, slug, state):
    """Put a game on my list in `state`, or move it to `state`.

    A game I'm done with ended today, until set_ended_on says otherwise. Up
    next gets it as its last game. Wanting to play it undoes saying I'm not
    interested in it."""
    check_state(state)
    gid = game_id(conn, slug)
    conn.execute("DELETE FROM not_interested WHERE game_id = ?", (gid,))
    old = conn.execute("SELECT * FROM list_entries WHERE game_id = ?", (gid,)).fetchone()
    if old and old["state"] == state:
        conn.commit()
        return
    position = ended_on = None
    if state == "next":
        position = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM list_entries").fetchone()[0]
    if state in DONE_STATES:
        was_done = old and old["state"] in DONE_STATES
        ended_on = old["ended_on"] if was_done else datetime.date.today().isoformat()
    t = now()
    conn.execute(
        """INSERT OR REPLACE INTO list_entries (game_id, state, added_at, state_at, position, ended_on)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (gid, state, old["added_at"] if old else t, t, position, ended_on),
    )
    conn.commit()


def set_ended_on(conn, slug, value):
    """Say when I finished or dropped a game."""
    check_ended_on(value)
    gid = game_id(conn, slug)
    changed = conn.execute(
        f"""UPDATE list_entries SET ended_on = ?
            WHERE game_id = ? AND state IN ({", ".join("?" for _ in DONE_STATES)})""",
        (value, gid, *DONE_STATES),
    ).rowcount
    conn.commit()
    if not changed:
        raise ValueError(f"{slug} is not played or dropped")


def restore_entry(conn, slug, entry):
    """Put a game's place on my list back as `snapshot` gave it, to undo a change."""
    check_state(entry.get("state"))
    check_ended_on(entry.get("endedOn"))
    gid = game_id(conn, slug)
    conn.execute("DELETE FROM not_interested WHERE game_id = ?", (gid,))
    conn.execute(
        """INSERT OR REPLACE INTO list_entries (game_id, state, added_at, state_at, position, ended_on)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (gid, entry["state"], entry.get("addedAt") or now(), entry.get("stateAt") or now(),
         entry.get("position"), entry.get("endedOn")),
    )
    conn.commit()


def order_next(conn, slugs):
    """Order the games in Up next like `slugs`."""
    for position, slug in enumerate(slugs, 1):
        conn.execute(
            "UPDATE list_entries SET position = ? WHERE state = 'next' AND game_id = ?",
            (position, game_id(conn, slug)),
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


def genres_of(tags, store_genres):
    """A game's GENRES from its Steam tags, or the store's own genres when it has none."""
    top = set((tags or [])[:TOP_TAGS])
    found = [genre for genre, names in GENRES.items() if top.intersection(names)]
    return found or [g for g in store_genres if g in GENRES]


def snapshot(conn):
    """Everything the site shows, as one JSON-ready dict."""
    sections = [_row(r) for r in conn.execute("SELECT * FROM inspiration_sections ORDER BY position")]
    rows = conn.execute(
        """SELECT g.*,
                  l.state AS l_state, l.added_at AS l_added_at, l.state_at AS l_state_at,
                  l.position AS l_position, l.ended_on AS l_ended_on,
                  i.section_id AS i_section, i.position AS i_position, i.blurb AS i_blurb,
                  i.caveat AS i_caveat, i.pick AS i_pick, i.tga AS i_tga, i.added AS i_added, i.why AS i_why,
                  n.game_id IS NOT NULL AS n_not_interested
           FROM games g
           LEFT JOIN list_entries l ON l.game_id = g.id
           LEFT JOIN inspiration i ON i.game_id = g.id
           LEFT JOIN not_interested n ON n.game_id = g.id
           ORDER BY g.name COLLATE NOCASE"""
    )
    games = []
    for r in rows:
        game = {_camel(k): (json.loads(r[k]) if k in JSON_COLUMNS and r[k] else r[k])
                for k in r.keys() if not k.startswith(("l_", "i_", "n_"))}
        game["tags"] = game["tags"] or []
        game["genres"] = genres_of(game["tags"], game["genres"])
        game["notInterested"] = bool(r["n_not_interested"])
        game["list"] = _row(r, "l_") if r["l_state"] else None
        if r["i_section"]:
            game["inspiration"] = _row(r, "i_")
            game["inspiration"]["pick"] = bool(game["inspiration"]["pick"])
        else:
            game["inspiration"] = None
        games.append(game)
    return {"sections": sections, "games": games}
