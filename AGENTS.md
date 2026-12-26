# Games to play

A list of games David wants to play, served from butbox to his tailnet at
https://games.tailbfde08.ts.net/. David uses it on his phone, as a Home Screen
app, and in a browser on his computer. Design and test it at phone size and at
desktop widths from 760 to 1920 px. It is one page with four lists behind tabs:

- Playing: the games in the state playing, each as a big card on the phone.
- Played: the games in the states played and dropped, grouped by the year he
  finished them.
- Backlog: the games on his list in the states next, paused and backlog. He
  orders Up next by dragging. The app opens here.
- Inspiration: games to consider, the most recently added first. The sections
  of `data/inspiration.json` are the batches they came in: the best indie games
  of 2026 from research done on 26 Nov 2026, the to-play list from David's old
  Google Sheet "Games", added 1 Dec 2026, and "From gaming sites", which the
  suggestion search below adds to twice a week. Each section's `added` date
  orders the list, or a game's own `added` date when it has one. A game can be
  added to the list, which moves it to Backlog until it leaves the list again,
  or marked "Not interested", which hides it until he undoes it. A game whose
  Metacritic page misses its ports, such as Red Dead Redemption, lists its
  `platforms` in `data/inspiration.json`.

Each list can be searched, sorted, grouped and filtered, and the phone
remembers the choice. `site/lists.js` has that logic, `site/game.js` a game's
row and details, `site/ui.js` the dialogs and helpers, and `site/app.js` the
page. The genres come from Steam's player tags, which `GENRES` in
`scripts/db.py` maps.

David wants plain lists: no ratings, notes, prices, picks for him or adding
games on the site.

From 760 px wide and 480 px tall, the list is a column on the left and the
selected game shows in a pane next to it instead of in a dialog. The arrow keys
step through the list and `/` goes to the search. The same condition is in
`site/app.js`, as `wide`, and at the end of `site/styles.css`.

Removing a game deletes its images, so a test copy of the data directory needs
its own copy of `img/`, not a link to the real one.

The design follows "How to unslop your UI" by @gkurttech, which David chose:
show each fact once, no dots between words, the font sizes 12, 14, 16, 20 and
28 only, orange only for actions and the current tab, white for chosen chips,
and no font weight that changes on selection. A game's state changes on its
own page, so rows on his list have no button for it.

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
5. A game that isn't on Steam has no `tags`, so set a few of Steam's that fit,
   such as `tags='["Life Sim", "Cozy"]'`.
6. Tell David what you added: name, studio, scores, platforms and trailer.

A game that isn't on Steam gets YouTube thumbnails for images. You can set
`images` by hand, as `data/inspiration.json` does for Orbitals.

## Adding played games

David may send names of games he has played, with or without years. Add each
with `python3 scripts/games.py add "Name" --state played --ended 2023`, or
`--state dropped`. `--ended` takes a date, a year or `unknown`, and without it
the game ended today. Check that each is the right game on Metacritic and
Steam, as above. `set SLUG ended_on=2023` changes when it ended.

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
   - Not one David turned down in the chat: shapez 2.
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

## Rogan's recommendations

Once a week a check adds the games Rogan (@roganplaysgames) recommends to the
inspiration page. A watch on butbox messages the chat "Gaming backlog" (642),
and that chat starts an agent that does this:

1. List what he posted in the last 8 days, which overlaps the last check by a
   day. The feed
   https://www.youtube.com/feeds/videos.xml?channel_id=UCXaNjez7JyJ_JDFEKrC8JmQ
   has his videos and shorts with dates and descriptions. `nix run
   nixpkgs#yt-dlp -- --flat-playlist --playlist-end 20 --print
   "%(webpage_url)s | %(timestamp>%F)s | %(description)j"
   https://www.tiktok.com/@roganplaysgames` has his TikToks, whose captions
   often name the games. He posts most shorts on both.
2. Find the games he recommends. When the caption doesn't name them, open the
   video on YouTube in the browser and read its chapters, captions and frames,
   since YouTube refuses downloads. Skip sponsored videos (#AD, #sponsored,
   "Partner"), jokes and videos that don't recommend games.
3. Add those that are out now on PC, Mac, PS5 or Switch 2 and aren't on the
   site, at most ten a run, the ones he praises most first. His word is enough,
   so they need no minimum score or number of reviews. Leave games marked "Not
   interested" as they are.
4. Look up, check, add and land each as in steps 3 and 4 of "Suggestions", with
   a `--why` such as "Rogan (roganplaysgames) ranked it number 7 in his top 10
   indie games of 2026."
5. End with the games you added, each with its studio, scores, platforms, what
   he said and a link to the video. Name the ones you left out because they
   aren't out yet or were over ten. Say so if there was nothing new.

## Running it

`python3 scripts/games.py --help` lists every command. `show SLUG` prints a
game, and `set` changes any field.

- `flake.nix` builds the site as a package. Its program runs `scripts/serve.py`
  on `$PORT`. It runs on butbox as the tailnet site `games`, from
  `~/.local/share/games`, where `app` links to a build of this repo. A change
  to the site goes live once it is pushed and this runs in that directory:
  `nix build github:davidpdrsn/gaming-backlog --refresh --out-link app && ax site publish games --command ./app/bin/gaming-backlog`
- `python3 scripts/games.py` in this checkout uses the same data directory as
  the site, so it changes what the site shows.
- `python3 scripts/games.py seed` loads `data/inspiration.json` into the
  database and downloads missing images. It leaves the list alone. A new data
  directory needs it before the site works, and then `fill`, which looks up the
  Steam tags and store pages that games miss.
- `scripts/make-icons.sh` renders `icons/icon.svg` into the Home Screen icons.
