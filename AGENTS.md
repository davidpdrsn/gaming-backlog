# Games to play

A list of games David wants to play, served from this Mac to his tailnet at
https://games.tailbfde08.ts.net/. It has two pages:

- My games (`site/index.html`): the games on his list, grouped by state. The
  states are backlog, next, playing, played and dropped.
- Inspiration (`site/inspiration.html`): the best indie games of 2026, from
  research done on 26 Nov 2026. Each card can be added to the list.

Everything lives in SQLite at `data/games.db`. `scripts/db.py` has the schema.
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

## Sales

`python3 scripts/games.py prices` checks the Steam (in euros) and PlayStation
Store (in Danish kroner) prices of the games in backlog and next, stores them
in the `prices` table and prints the sales that started since the last check.
PS Plus prices are left out. The site shows sale tags on the list and the
prices in a game's dialog.

Two watches in the agent app run it. Watch 159 runs `prices --notify` every 3
days at 10:00. Its time limit is 12 hours because the Mac is often asleep then:
the agent app runs the check during a wake of a few seconds, and the check
finishes at a later wake. `--notify` fires the agent app's `games-on-sale` event when
there are new sales, and watch 145 turns that into a message to the chat
"Best indie games of 2026" (405707), which tells David.

`python3 scripts/games.py --help` lists every command. `show SLUG` prints a
game, and `set` changes any field.

## Running it

- A launchd agent, `~/Library/LaunchAgents/com.davidpdrsn.indie-games-2026.plist`,
  runs `scripts/serve.py` on 127.0.0.1:8417. The tailnet URL is the Tailscale
  Service `svc:games`, set up as the `games` site in
  `~/config/nix/home/tailnet-sites.nix`. Restart the server after changing
  Python code:
  `launchctl kickstart -k gui/$(id -u)/com.davidpdrsn.indie-games-2026`.
- `python3 scripts/games.py seed` loads `data/inspiration.json` into the
  database and downloads missing images. It leaves the list alone. A fresh
  checkout needs it before the site works.
- `data/games.db`, `data/cache/` and `site/img/` are not in git.
- `scripts/make-icons.sh` renders `icons/icon.svg` into the Home Screen icons.
