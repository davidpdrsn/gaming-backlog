"""The games database, data/games.db, shared by serve.py and games.py.

`games` holds what we know about a game. A game is on my list when it has a
row in `list_entries`, and in the inspiration set when it has a row in
`inspiration`. A game in neither is deleted, together with its images.
"""

import datetime
import json
import pathlib
import shutil
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data/games.db"
IMG_DIR = ROOT / "site/img"

STATES = ("backlog", "next", "playing", "played", "dropped")
PLATFORMS = ("pc", "mac", "ps5", "switch2")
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
  tga TEXT NOT NULL DEFAULT '[]'
);
"""


class NotFound(Exception):
    pass


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    return conn


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def game_id(conn, slug):
    row = conn.execute("SELECT id FROM games WHERE slug = ?", (slug,)).fetchone()
    if row is None:
        raise NotFound(slug)
    return row["id"]


def set_state(conn, slug, state):
    """Put a game on my list in `state`, or move it to `state`."""
    if state not in STATES:
        raise ValueError(f"unknown state {state!r}, expected one of {', '.join(STATES)}")
    gid = game_id(conn, slug)
    t = now()
    conn.execute(
        """INSERT INTO list_entries (game_id, state, added_at, state_at) VALUES (?, ?, ?, ?)
           ON CONFLICT (game_id) DO UPDATE SET state = excluded.state, state_at = excluded.state_at
           WHERE list_entries.state != excluded.state""",
        (gid, state, t, t),
    )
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
                  i.caveat AS i_caveat, i.pick AS i_pick, i.tga AS i_tga
           FROM games g
           LEFT JOIN list_entries l ON l.game_id = g.id
           LEFT JOIN inspiration i ON i.game_id = g.id
           ORDER BY g.name COLLATE NOCASE"""
    )
    games = []
    for r in rows:
        game = {_camel(k): (json.loads(r[k]) if k in JSON_COLUMNS and r[k] else r[k])
                for k in r.keys() if not k.startswith(("l_", "i_"))}
        game["list"] = _row(r, "l_") if r["l_state"] else None
        if r["i_section"]:
            game["inspiration"] = _row(r, "i_")
            game["inspiration"]["pick"] = bool(game["inspiration"]["pick"])
        else:
            game["inspiration"] = None
        games.append(game)
    return {"sections": sections, "games": games}
