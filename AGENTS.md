# Games to play

A list of games David wants to play, served from butbox to his tailnet at
https://games.tailbfde08.ts.net/. It has two pages:

- Backlog (`site/index.html`): the games on his list, grouped by state. The
  states are backlog, next, playing, played and dropped.
- Inspiration (`site/inspiration.html`): one list of games to consider, the
  most recently added first. The sections of `data/inspiration.json` are the
  batches they came in: the best indie games of 2026 from research done on
  26 Nov 2026, the to-play list from David's old Google Sheet "Games",
  added 1 Dec 2026, and "From gaming sites", which the suggestion search below
  adds to twice a week. Each section's `added` date orders the list, or a
  game's own `added` date when it has one, and the sections are also its
  filter chips, which `site/inspiration.html` lists. Each card can be added to the list, which
  moves it to Backlog until it leaves the list again, or marked "Not
  interested", which hides it until he undoes it. A game whose Metacritic page
  misses its ports, such as Red Dead Redemption, lists its `platforms` in
  `data/inspiration.json`.

Everything lives in SQLite at `~/.local/share/games/games.db`,
next to the images in `img/` and the lookup cache in `cache/`. `GAMES_DATA`
moves that directory. `scripts/db.py` has the schema.
The site changes list states and removes games through the API in
`scripts/serve.py`. Adding new games is a chat job, described below.

## Adding a game

When David names a game he wants to play or was recommended:

1. Run `python3 scripts/games.py add "Name"`. Add `--state next` if he says he
   wants to play it next. The command looks the game up on Metacritic (scores,
   developer, publisher, release date, platforms), Steam (summary, genres,
   screenshots, PC and Mac) and YouTube (trailer). It downloads the images and
   puts the game on the list. Then it prints the game as JSON, and the
   candidates it chose from on stderr.
2. Check the output:
   - Is it the right game on Metacritic and Steam? If not, run
     `python3 scripts/games.py remove SLUG` and add it again with `--mc SLUG`,
     `--steam APPID` or `--no-steam`.
   - Is the trailer an official trailer, ideally the launch trailer? If not,
     find a better one and run `python3 scripts/games.py set SLUG
     trailer='{"id": "...", "title": "...", "channel": "..."}'`. The site
     embeds trailers, so check that the video can be embedded:
     `https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=ID`
     returns 200 when it can.
   - The platforms are pc, mac, ps5 and switch2. Those are the only ones David
     cares about. PS4 games count as ps5 and Switch games as switch2, because
     those consoles run them.
   - For a PS5 game, `add` looks for the PlayStation Store product with the
     exact same name and stores it as `ps_product`. If `psProduct` is null or
     wrong, find the product on https://store.playstation.com/en-dk and run
     `python3 scripts/games.py set SLUG ps_product=UP1980-PPSA33741_00-...`,
     the id from the product URL.
   - For a Switch 2 game, `add` likewise looks for the Nintendo eShop game
     with the exact same name and stores its id as `eshop_nsuid` and its page
     as `eshop_url`. If they're null or wrong, search
     `https://searching.nintendo-europe.com/en/select?q=NAME&fq=type:GAME&wt=json`
     and run `python3 scripts/games.py set SLUG eshop_nsuid=70010000126906
     eshop_url=https://www.nintendo.com/en-gb/Games/...`, from the result's
     `nsuid_txt` and `url`.
3. Add the OpenCritic score if the game has one. The API needs a key, so use
   the browser: search https://opencritic.com, then run `python3
   scripts/games.py set SLUG oc=88 oc_reviews=53 oc_recommend=96
   oc_path=20180/esoteric-ebb`.
4. Optionally set `team_note`, a short line about the studio such as "Makers
   of Furi and Haven" or "Solo developer".
5. Tell David what you added: name, studio, scores, platforms and trailer,
   and the price if it's on sale.

A game that isn't on Steam gets YouTube thumbnails for images. You can set
`images` by hand, as `data/inspiration.json` does for Orbitals.

## Suggestions

Twice a week a search adds popular, well reviewed indie games to the
inspiration page. Watch 41 on butbox messages the chat "Gaming backlog" (642
on butbox) every 3.5 days, and that chat starts an agent that does this:

1. Read what gaming sites praise lately: IGN, Kotaku, This Week in Videogames
   (thisweekinvideogames.com), Rock Paper Shotgun, PC Gamer, Eurogamer,
   GameSpot, Polygon and Nintendo Life. Their reviews, best-of lists, "games
   you missed" pieces and indie roundups are where to look. Use `curl` for
   pages and RSS feeds that answer it, and the browser for those that don't.
   Then check what OpenCritic (https://opencritic.com/browse/all/last90) and
   Metacritic (new releases) rate highest.
2. Pick the games that fit all of these:
   - Indie: a small studio or solo developer. Indie publishers such as
     Annapurna, Devolver, Raw Fury, Panic and Team17 count, big studios don't.
   - Well reviewed: an OpenCritic or Metacritic score of 80 or more from at
     least about 10 reviews, or Very Positive or better on Steam from
     thousands of players when critics didn't review it much.
   - Popular: several sites cover it, or many players review it on Steam.
   - Out now, and on PC, Mac, PS5 or Switch 2 (PS4 and Switch count).
   - Not already on the list or the inspiration page, and not marked "Not
     interested". `suggest` refuses games that are already there.
   Add at most five a run, the best first. Adding none is fine when nothing
   new fits.
3. For each game, look up its OpenCritic score in the browser, then run
   `python3 scripts/games.py suggest "Name" --dry-run --why "..."` with the
   OpenCritic options, and check what it found as in "Adding a game" step 2:
   the right game on Metacritic and Steam, and an official trailer. Fix a
   wrong match with `--mc`, `--steam`, `--no-steam` or `--trailer`, then run
   it without `--dry-run`. `--why` is one or two sentences on why it's
   suggested, such as "IGN gave it 9/10 and Kotaku called it the best
   metroidvania of the year." `--team-note` takes a line about the studio.
4. `suggest` writes `data/inspiration.json`. Commit it with `but` and land it
   with `but merge`. The site shows the new games at once, since `suggest` also
   writes the database.
5. End with the games you added, each with its studio, scores, platforms and
   why, or say that nothing new fit.

## Sales

`python3 scripts/games.py prices` checks the Steam (in euros), PlayStation
Store and Nintendo eShop (both in Danish kroner) prices of the games in backlog
and next, stores them in the `prices` table and prints the sales that started
since the last check. PS Plus prices are left out. The site shows sale tags on
the list and the prices in a game's dialog.

Two watches on butbox run it. Watch 16 runs `prices --notify` every 3 days at
10:00. `--notify` fires the agent app's `games-on-sale` event when there are
new sales, and watch 15 turns that into a message to the chat "Gaming backlog"
(642 on butbox), which tells David.

`python3 scripts/games.py --help` lists every command. `show SLUG` prints a
game, and `set` changes any field.

## Running it

- `flake.nix` builds the site as a package. Its program runs `scripts/serve.py`
  on `$PORT`. It runs on butbox as the tailnet site `games`, from
  `~/.local/share/games`, where `app` links to a build of this repo. A change
  to the site goes live once it is pushed and this runs in that directory:
  `nix build github:davidpdrsn/gaming-backlog --refresh --out-link app && ax site publish games --command ./app/bin/gaming-backlog`
- `python3 scripts/games.py` in this checkout uses the same data directory as
  the site, so it changes what the site shows.
- `python3 scripts/games.py seed` loads `data/inspiration.json` into the
  database and downloads missing images. It leaves the list alone. A new data
  directory needs it before the site works.
- `scripts/make-icons.sh` renders `icons/icon.svg` into the Home Screen icons.
