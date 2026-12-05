# latecup-data

The data behind **Latecup**, a map of coffee shops that are open late (New York City first). Once a day it reads cafés from OpenStreetMap, keeps the ones that close at 20:00 or later, replaces their hours with the ones we confirmed from the shops' own sites, and publishes two small files the app and the web map download:

```
https://juicypasta.github.io/latecup-data/v1/manifest.json
https://juicypasta.github.io/latecup-data/v1/nyc.json
```

The file format is in [FORMAT.md](FORMAT.md). Current numbers are in [docs/coverage.md](docs/coverage.md); how right the hours are is in [docs/accuracy.md](docs/accuracy.md).

The pipeline builds 32 US metro areas ([Areas](#areas)), with chain stores' hours read from the chains' own store locators ([The chain layer](#the-chain-layer)). An area is published when its file says `"live": true`, and until the rest go on that is New York alone ([Turning the country on](#turning-the-country-on)). What all 32 hold when built together is in [docs/coverage-us.md](docs/coverage-us.md).

## Contributing

Know a café whose hours are wrong here, or a late one that's missing? [CONTRIBUTING.md](CONTRIBUTING.md) has the three ways to fix it: a button on the [web map](https://juicypasta.github.io/latecup/), an issue form, or a pull request with one JSON file.
The hours have to come from the shop's own page, never from a listing site.

## Licence and credit

- The feed and the data files here are a database derived from OpenStreetMap: **Open Database License (ODbL) 1.0**. Credit: **© OpenStreetMap contributors**.
- Neighbourhood polygons: NYC Department of City Planning, 2020 Neighborhood Tabulation Areas (NYC Open Data, public domain).
- Map styles (`styles/`): made for the OpenMapTiles schema and served with [OpenFreeMap](https://openfreemap.org)'s free tiles. Credit on the map: **© OpenFreeMap © OpenMapTiles Data from OpenStreetMap**.
- The code is MIT ([LICENSE](LICENSE)).

This project only reads OpenStreetMap. It never edits it.

## Where the hours come from

Every place in the feed says where its hours come from (`src`) and when they were checked (`checked`):

| `src` | Meaning |
|---|---|
| `shop` | We read them on the shop's own website, its ordering page, or its official Instagram or Facebook |
| `brand` | We read them on the chain's own store locator, or the chain layer did |
| `visitors` | Visitors sent them from the app and agreed on them. We have not read the shop's page. No area publishes these yet |
| `osm` | The OpenStreetMap `opening_hours` tag. Not confirmed by us |

When a place has more than one, the first of these wins:

1. a `closed` or `exclude` record: the place is off the map;
2. a reading written by hand (`overrides/`, `additions/`);
3. the chain layer;
4. what the weekly store-page pass wrote (`"by": "confirm_brand"`), only for a store the layer has no hours for;
5. a visitors' record (`visitors/`);
6. OpenStreetMap.

The publish guard (below) stands in front of 2 to 5. Hours it holds back fall through to the next source.

**Never used:** Google Maps, Yelp, TripAdvisor, Foursquare or any other listing site, and never a guess. A place whose hours are unknown, or whose OSM string the parser is not certain about, is left out of the feed and waits on the to-confirm list (`https://juicypasta.github.io/latecup-data/ops/to-confirm.json`).

Confirmed hours live in [`overrides/`](overrides/), one JSON file per place id, so they survive every OSM refresh:

```json
{
  "id": "n1234567890",
  "name": "Example Coffee House",
  "hours": [[[480,1500]],[[480,1500]],[[480,1500]],[[480,1500]],[[480,1560]],[[540,1560]],[[540,1380]]],
  "src": "shop",
  "source": "https://example.com/visit",
  "checked": "2026-11-24",
  "osm_hours": "Mo-Su 08:00-22:00",
  "note": "The shop's site says 1 AM; OSM said 10 PM. The shop wins."
}
```

`hours` is the weekly table of FORMAT.md (Monday first, minutes from midnight, `close` may pass 1440). `src` is `shop` or `brand`. `source` is the exact page the hours were read on. A shop that has closed for good gets `{"id": …, "closed": true, "source": …, "checked": …}` and leaves the feed. Optional `name`, `addr`, `cat`, `phone`, `web`, `ig` replace the OSM values.

**To add or fix one by hand:**

```sh
python tools/override.py n1234567890 "Mo-Th 08:00-24:00; Fr-Sa 08:00-02:00; Su 09:00-22:00" \
    --source https://example.com/visit --src shop
git add overrides/ && git commit -m "Confirm Example Coffee House" && git push
```

**Quarantined votes.** [`quarantine.json`](quarantine.json) lists periods whose votes and reports must never be counted: `{"platform": "android", "from": "2026-11-24", "until": null, "why": "…"}`. The hourly `votes` step drops every row of that platform whose New York date is `from` or later and that is before the rule's end, before it counts anything, and its log line says how many it dropped. The end is `until`: a date means through that New York day, an instant with its zone (`"2026-12-08T14:00:00Z"`) means strictly before that moment, and `null` means still running. The platform comes from the reports CSV's optional fifth column (`ios`, `android`, `web` or blank). **To end a rule, set `until`. Never delete a rule:** the rows of that period would be counted again.

A rule can end by itself the hour an app goes on sale: `"ends_on_sale": "6839014629"` (the App Store id). While its `until` is `null`, every `votes` run asks the App Store's public lookup (`https://itunes.apple.com/lookup?id=6839014629&country=us`). The first run that finds the app sets `until` to the start of its own UTC hour, counts with it straight away, and commits that `until` to `quarantine.json` on `main`: one commit that touches nothing else, built on whatever `main` has then, never forced (`latecup_data/onsale.py`). App Review's taps come before the approval and the lookup trails the release by about an hour, so nothing a reviewer sent gets through. A lookup that fails, times out or finds nothing keeps the rule running. If the commit doesn't land, the next run finds the app again and commits its own hour. An end somebody wrote by hand in the meantime stands. iOS has two rules: 2026-11-24 to 2026-11-29 (TestFlight, App Review of 1.0.0 and our release checks, which had left four test ratings on New York cafés) and the App Review of 1.1.0 from 2026-11-30, which ends on sale.

**The publish guard.** Confirmed hours that leave a place closed four or more days a week, or open on other days than OpenStreetMap has, are not published as confirmed on the first reading: the place keeps its OpenStreetMap hours and appears under `recheck` in `ops/to-confirm.json`. Look at the source again, then add `--second-look YYYY-MM-DD` to the command (or `"second_look": "YYYY-MM-DD"` to the record).

The push starts the `refresh` workflow, which rebuilds and publishes. The hours argument is OSM `opening_hours` syntax; the tool refuses a string the parser is not certain about.

Places OpenStreetMap lacks are in [`additions/`](additions/) (`x-<slug>.json`: name, coordinates, address, category, hours, source, date). Each needs hours from an allowed source, like an override.

**Visitors' hours** are in `visitors/`, one file per place, written by the hourly `votes` job and by nothing else. The build only reads them. Such a table stands over OpenStreetMap's hours, or over none, and under everything we or a chain's locator read. The publish guard applies to it. It is used only in an area whose file says `"visitors": true`, and no area's does yet. A place whose visitors' hours never reach 20:00 leaves the late map and goes into the help file with those hours, so somebody who knows better can still find it and say so. A file that is not a valid record is left out and named in the area's run statistics (`ops/stats.json`, `ops/<id>/stats.json`). The folder does not exist until the first record is written.

The files in `overrides/`, `additions/` and `visitors/` themselves are New York's. Another area's records go in a subfolder named for it (`overrides/chicago/n1234567890.json`; `tools/override.py --area chicago`), so no folder grows past what GitHub will list.

## Areas

The feed is cut into areas: a rectangle with a time zone, a places file and a votes file. Each is one file in [`areas/`](areas/):

```json
{
 "id": "chicago",
 "name": "Chicago",
 "tz": "America/Chicago",
 "center": [41.8781, -87.6298],
 "zoom": 12,
 "bbox": [-88.05, 41.6, -87.5, 42.15],
 "pull": {"kind": "bbox"},
 "hoods": null,
 "city": "addr:city",
 "live": false
}
```

| Key | |
|---|---|
| `id` | The area's slug. It names its files (`chicago.json`, `chicago-votes.json`) and cannot change once published |
| `name`, `tz`, `center`, `zoom`, `bbox` | What the manifest says about the area. `tz` is a canonical IANA zone (`America/Phoenix`, `America/Detroit`, `Pacific/Honolulu`), `bbox` is west, south, east, north, `center` is where a map opens |
| `pull` | How OpenStreetMap is asked: `{"kind": "area", "wikidata": "Q60"}` (New York, by its boundary) or `{"kind": "bbox"}` (the rectangle; several rectangles share one Overpass request) |
| `clip` | Optional polygon. Only places inside it belong to the area. Detroit's box reaches Windsor, Ontario and San Diego's dips below the border: their `clip` keeps to the US side |
| `hoods` | Where neighbourhood names come from: `"nta2020"` (New York's polygons, which also give the borough) or `null`. An area with `null` has no `hood` on its places yet |
| `city` | `"addr:city"`: the place's `city` is the OpenStreetMap tag, when there is one. `null` in New York, which has boroughs |
| `visitors` | Optional. `true`: visitors' hours (`visitors/`) are published in this area as `src` `visitors`, and with `area_fields` on its manifest entry says `"visitors": true`, so the app can tell a visitor what a sent table will do. Left out, it is `false`, in every area: the platform of a report is whatever its sender writes, so "two installs" can be one script, and an area publishes such hours only once I have decided it should. New York also waits for a rise of `min_build`: the app that is out (1.0.0) reads New York's file and shows a `src` it does not know as OpenStreetMap's |
| `live` | `true`: a plain run builds it, so the daily job publishes it |

**A plain `python -m latecup_data.run` builds the live areas only.** `--area chicago` (it may be given more than once) builds the named ones and leaves the rest of the site's manifest as it is; `--area all` builds every file in `areas/`. Whatever is built, the manifest lists New York first: the app that is out (1.0.0) reads `cities[0]`, and it reads every other entry closely enough that one wrongly typed field would make it drop the whole manifest. `validate.released_app` is that app's parser as code, and nothing is written unless every entry passes it.

Per area: one places file, one votes file and one help file, the chain rule (a brand with 5 or more locations in the area), the 20 % shrink guard, and the working files. New York's working files stay in `ops/` (`ops/to-confirm.json` and the rest); another area's are in `ops/<id>/`.

**One failing area never stops the others.** An area whose OpenStreetMap pull failed, whose only pull is of older data than its file was built from ([Never back in time](#how-it-runs)), whose new file fails validation, or that lost more than 20 % of its places keeps its last good places file and its manifest entry exactly as they were. The others are published, and the run's log and the job summary say which areas were kept and why. An area that fails before it was ever published is not in the manifest. New York is no exception, except that the job then fails after publishing the others, so somebody hears of it. The manifest is still checked as a whole before anything is written, the first release's parser included. When no area could be built, nothing is written.

**The help file** (`<id>-help.json`, [FORMAT.md](FORMAT.md)) is what the build has left over: the independent cafés it knows that are not on the late map and that nobody has confirmed, because there are no hours anybody can use or because the OpenStreetMap hours never reach 20:00. The app shows them to visitors who can fill in the hours. It is written when `area_fields` is on ([The switches](#the-switches)).

A place outside New York has no `boro` and, until an area gets polygons of its own, no `hood`. It carries `city` where OpenStreetMap or the chain's locator gives one.

## The chain layer

Chains publish their stores' hours on their own store locators, and [All The Places](https://www.alltheplaces.xyz) reads those locators about once a week and publishes what it read (CC0). `--chains atp` adds them to a build:

```sh
.venv/bin/python -m latecup_data.run --site work/site-us --area all --osm-dir work/pulls --chains atp
```

It downloads 19 chains' files into `work/atp/` (not in git; about 4 MB to fetch, 33 MB on disk), matches every store to its OpenStreetMap place in the area, and gives the place the store's hours as `brand`, dated with the day the locator was read. A store OpenStreetMap lacks becomes a place with the id `x-<chain>-<the chain's own store number>`. **It is off until `chain_layer` is switched on** ([The switches](#the-switches)); `--chains atp` and `--chains off` overrule the switch for one run. The downloads stop after six minutes: a run goes on with the files it already has, and stops only when it has none.

The rules, in the order they bite (`latecup_data/atp.py`, `build.py`):

- **A week with a holiday in it is not used.** Starbucks' locator shows the next seven days, and it is not alone: Krispy Kreme's and Philz' Thursdays moved in about 90 % of stores in the Thanksgiving and Christmas weeks of 2025, and Dunkin's pages carried Thanksgiving hours on the day. No chain is known to keep a standing week through a holiday, so the rule holds for all of them, with the day after Thanksgiving and Easter added to the manifest's holidays. An earlier week's file is used when there is one within five weeks.
- **A spider that drops a weekday is not used at all.** Tim Hortons had no Thursday in any of 682 stores, five weeks running.
- **A store matches a place of the same brand at the same address**: house number and street name, within 250 m, each the nearest of its brand to the other. Two different addresses are never one shop, however close. A store that stays unmatched next to a place of its brand is not added as a second pin.
- **A reading written by hand wins**, whatever the dates. What the weekly store-page pass wrote (`"by": "confirm_brand"`) does not: the layer's hours replace it, and it is used only for a store the layer has no hours for (All The Places gives none for a Dunkin' that is open 24 hours).
- **A place we took off the map stays off**, with one exception. The store-page pass took stores off because their page no longer answered, and a dead link is not a closed store: four of the five Dunkin' it took off on 2026-11-24 were still on Dunkin's site ([docs/accuracy.md](docs/accuracy.md)). Such an `exclude` (its `source` is the store's own page on the chain's locator, or it says `"by": "confirm_brand"`) gives way when the locator lists the store at that address with hours, in a reading newer than the record. Every other `exclude` holds, and every `closed`.
- **A chain's store is a chain's store.** Without the layer a brand is a chain in an area from five locations on. With it, a store of one of the 19 chains carries the chain's slug however few of them the area has. Counted by fives, three Krispy Kreme in one metro were three independent cafés with confirmed hours, and the area's coverage line said so. The same goes, with the layer on, for 32 brands that are chains across the country and that the layer does not read (`chains.NATIONAL`: Gong Cha, Chagee, Capital One Café, Mochinut and the rest). On the saved pulls of 2026-11-27 that takes 10 places off the Bay Area's late independents, 33 off Los Angeles' and 9 off New York's.
- **One reader per chain.** With the layer on, the weekly store-page pass stands down (`brand.yml` and `tools/confirm_brand.py` read the switch), so a store's hours never flip between two readers fifteen minutes apart.
- **"Open 24 hours" is not taken on the data's word.** A locator's 00:00–00:00 means closed on some days and all day on others, and by the time it reaches us it has been read one way. A 24-hour day counts only where OpenStreetMap says the same.
- **The publish guard applies**: a table closed four days a week, or open on other days than OpenStreetMap has, is held back and listed under `recheck`.
- Hours the strict parser is not certain of, and spans that are not believable, are not used.

Before trusting it: `tools/audit_chain_layer.py` compares the layer with the chain hours we read ourselves, and [docs/accuracy.md](docs/accuracy.md) has the result of 2026-11-26. One thing to know from it: All The Places' Dunkin' closing times are the store page's pick-up hours, 15 minutes before the store's own.

## Visitors' hours

A visitor can do more than say "these hours are right". The app and the web map send the week as the visitor says it is (a `fix`), or a café the feed does not have at all (an `add`), and the hourly `votes` job reads those rows with the rest. The rules are in [FORMAT.md](FORMAT.md#visitors-hours). In one line: one visitor flags; where an area has publishing on, two app installs that agree change the hours when nothing gets later, and three when a night ends later or the café had no hours; hours we read on the shop's own page are never changed by visitors.

**The ledger.** A change is a file in `visitors/`, one per place: `visitors/<id>.json` for New York, `visitors/<area id>/<id>.json` for another area.

```json
{"id": "n1234567890", "hours": [[[480,1380]],[[480,1380]],[[480,1380]],[[480,1380]],[[480,1500]],[[480,1500]],[[540,1320]]], "src": "visitors", "visitors": 2, "checked": "2026-12-03", "by": "votes"}
```

`visitors` is how many installs agree and `checked` the day of the newest of them, in the area's time zone. An install id is never written: not in the file, not in the commit, not in a log line. Only the hourly job writes these files, one commit per record, with a message that says what changed:

```
Visitors: Example Coffee House closes 23:00 Fri-Sat, 2 installs
```

and under it the place, the table before and after, the count and the date. A change that takes a place off the late map says `off the late map` in that first line, and one that would put a café on it says `new on the late map`. The job then starts `refresh`, which builds the record into the feed as `src` `visitors`: under a reading written by hand and under the chain layer, over OpenStreetMap's hours or none, and only in an area whose file says so (`"visitors": true` in `areas/<id>.json`).

- A record is rewritten when more installs agree, or when visitors agree on other hours. For the same hours its count never goes down.
- **To take a record out, delete the file and push.** Nothing else removes one, and it stays out: the job reads the history, and rows older than the deletion never write that record again. What visitors send after it counts as always. If the hours were simply wrong, the lasting fix is the usual one: read the shop's own page and write an override.
- Pull requests may not add or edit files in `visitors/`.

**The desk's lists.** Written by the same job when they change, and published with the votes files:

| File | What |
|---|---|
| `ops/proposals.json` (another area's in `ops/<area id>/`) | Every place with hours from visitors that are not published: the tables, how many app installs agree on each, how many flags came from the web, the newest date, and what it is waiting for. That is `1 more install`, `2 more installs`, `the next build` (the record is written) or `the desk`, with the reason: the hours are the shop's own, the publish guard, two groups that disagree, an area that does not publish visitors' hours, the daily limit, a run that would have written too many. What only the desk can settle comes first, and `off_map` marks hours that would take the place off the late map. Five tables a place at most (`more_tables`: how many more there are) |
| `ops/recheck.json` | As before, with the places a visitor sent hours for at the top (`fix`: how many installs agree on the leading table) |
| `ops/adds.json` | The cafés visitors would add, grouped within about 50 m: where, which area, the category, the tables, how many app installs (`n`) and how many others (`web`), the newest date, and the places we already have within 50 m (`near`). No names, because the report sheet does not pass them on. Never published as places: a café goes into `additions/` once someone has found it on its own page. The 500 most asked-for (`more`: how many the list leaves out) |
| `ops/reports.json` | The counts file, written every run. Latecup has no analytics, so what people send through the report form is the product analytics and the support inbox, and this is the count of it. Below |

**The counts file.** `https://juicypasta.github.io/latecup-data/ops/reports.json`:

```json
{
 "format": 1,
 "generated": "2026-12-05T14:37:12Z",
 "about": "…",
 "window_days": 60,
 "kinds": ["attest","rate","hours","closed","fix","add","notcafe","other","city"],
 "platforms": ["ios","android","web"],
 "days": [{"day": "2026-12-05", "metro": "nyc", "kind": "attest", "ios": 1, "android": 0, "web": 2}],
 "waiting": {
  "recheck": {"n": 6, "oldest": "2026-11-26", "metros": {"austin": 2, "nyc": 4}},
  "proposals": {"n": 0, "oldest": null, "metros": {}},
  "adds": {"n": 0, "oldest": null, "metros": {}},
  "notcafe": {"n": 0, "oldest": null, "metros": {}},
  "other": {"n": 0, "oldest": null, "metros": {}},
  "city": {"n": 0, "oldest": null, "metros": {}}
 },
 "handled": {"notcafe": "2026-12-01T10:33:00Z", "other": "2026-12-01T10:33:00Z", "city": "2026-12-01T10:33:00Z"}
}
```

- `generated` is the run's time (UTC). The file goes out with every run, so an old `generated` means the job stopped, not that nobody wrote.
- `days` has one row per day, area and kind with anything in it, for the last 60 days, sorted by day, then area (`null` last), then kind in the order of `kinds`. Every platform key is there, 0 included. `day` is the area's own date; `metro` is the area's id, or `null` for a city request, a row whose note doesn't parse, and a row whose place is in no area (those are dated in the report sheet's zone, New York's).
- A row counts when its time reads, its type is one of the nine, its platform is `ios`, `android` or `web`, it isn't a test row (place id `test`) and it isn't quarantined. It counts before the 30-a-day limit and the one-per-install rule of the votes files, so the number is what was sent. A row with a blank platform (a client that is neither the app nor the web map, like a test with curl) is left out: it can't be split.
- `waiting` is what waits for the desk. `recheck`: the places on `ops/recheck.json` (a report or a visitor's hours since the last check), dated by the oldest report that still counts. `proposals`: the entries of the proposals lists whose `waiting` is `the desk`, dated by their oldest table. `adds`: every café on `ops/adds.json` (they all wait for the desk), dated by its newest row, `more` included in `n`. `notcafe`, `other` and `city`: the rows newer than the desk's mark for that kind. `oldest` is the earliest of those dates, `null` when nothing waits; `metros` counts by area and leaves out what has none, so `city` has none.
- Counts only: no rows, notes, install ids, café names or city names. The report sheet never passes free text on anyway.

**The desk's marks.** [`handled.json`](handled.json), on `main`, written by hand whenever the desk has read the report sheet:

```json
{"about": "…", "handled": {"notcafe": "2026-12-01T10:33:00Z", "other": "2026-12-01T10:33:00Z", "city": "2026-12-01T10:33:00Z"}}
```

Each mark is an instant with its zone. A `notcafe`, `other` or `city` row newer than its kind's mark waits for the desk. Without the file, or with a mark that doesn't read, every row of that kind waits and the run says so in its log; the job doesn't fail for it. The counts file copies the marks (in UTC) to `handled`.

**Off by default.** No area publishes visitors' hours unless its file says `"visitors": true`, because the platform of a row is whatever the sender writes, so "two installs" can be two scripted posts. That holds until reports carry proof that they come from the real app on a real device.

With it off, everything else goes on as described: a fix flags the place, the leading table is the place's `prop`, and the desk's lists say what each place is waiting for. No record is written.

**Where it is on**, the count still cannot know who sent a row, and the fast direction (earlier hours) is also the one that takes a café off the map. So no more than ten records are written in one area for one day; the rest wait for the desk, and the list says why. A run that would write more than 25 records across all areas writes none of them, lists them for the desk with the reason, and fails: so many at once is far likelier an attack than a crowd. Every change is a commit with the table in it, and `quarantine.json` drops a platform's rows for a window of days.

**When these rules fail.** They are new, and they read what anybody can send. If anything in them goes wrong, the run leaves that part out (no `prop`, no record, the desk's list as it was), counts and publishes the confirmations, ratings and reports as always, and fails at the end, so that somebody hears of it.

**The app that is out.** Latecup 1.0.0 reads New York's votes file. `tools/released_app_check/votes.sh` runs that app's own parser on a votes file with `prop` in it and on the same file without: it must read both the same.

## How it runs

| Workflow | When | What |
|---|---|---|
| [`refresh`](.github/workflows/refresh.yml) | Daily at 09:17 UTC, on a push that changes the data or the pipeline, or by hand | Tests → OSM pull (Overpass) → classify → hours → overrides and additions → validate → publish as one commit on `gh-pages`. **Refuses to publish** a feed that fails validation, that lost more than 20 % of its places, or that would go back to older OpenStreetMap data; the job fails and the last good feed stays up |
| [`votes`](.github/workflows/votes.yml) | Hourly at :37, or by hand | Counts visitor confirmations, ratings, "hours wrong" reports and visitors' own hours from the report form (CSV at the URL in the secret `REPORTS_CSV_URL`) into each area's votes file (`v1/nyc-votes.json`), and writes the counts file (`ops/reports.json`). No OSM pull. Publishes every run, because the counts file carries the run's time. With no secret it writes an empty, valid file. Only counts and tables are published: no rows, no install ids. When visitors' hours have earned it, it commits the records to `visitors/` on `main` (on top of whatever was pushed in the meantime, never forced) and starts `refresh`. The run that first finds an app on sale commits the end of its quarantine rule to `quarantine.json` on `main` the same way |
| [`brand`](.github/workflows/brand.yml) | Mondays 07:07 UTC, or by hand | Reads the chains' own store locators again (Dunkin' store pages, Starbucks' locator data) and commits the hours to `overrides/` as `brand`. Starbucks' locator shows the next seven days, so that pass skips any week with a holiday in it |
| [`staleness`](.github/workflows/staleness.yml) | Every 6 hours | Fails if the published feed is older than 36 hours, does not match its manifest's hash, or no longer validates |
| [`tests`](.github/workflows/tests.yml) | On every push | `pytest`: the hours parser, the classifier, the validator, the build rules |

**Area by area.** `refresh` builds each live area by itself: several Overpass servers, at most 20 minutes for the pull, then overrides, additions, visitors' records and, when switched on, the chain layer. An area that fails is kept as it was and named in the job summary, and the others are published. The job fails when New York was kept, when no area could be built, or when the manifest as a whole does not validate; in the last two cases nothing is published and the last good feed stays up. Started by hand it can build a few areas only (`areas`) and leave the rest as they are.

**One reader per chain.** `brand` does nothing once `chain_layer` is on ([The switches](#the-switches)).

**The stale area is named.** `staleness` reads each area's own age from its run statistics, so an area that was kept shows up there, by name, after a day and a half.

**A pull request leaves `visitors/` alone.** `tests` fails one that adds, edits or deletes a file there. Only the hourly job writes those files, with a push to `main`, and the check does not run on pushes.

**The pull.** The public Overpass servers are busy for hours at a time, so the pull asks several (`latecup_data/osm.py` has the list and why it is in that order), leaves one that failed alone for 15 seconds, then 30, and so on up to 5 minutes, and gives up after 20 minutes in all. New York is one request and the other 31 areas are six. A server that has been answering and then says "busy" once is asked again before anybody else is. A request that every server turned down, or that one took two minutes to fail, is asked again in halves. No pull sends more than 120 requests. What nobody answered for is kept as it was, and the second daily run tries again. An answer the server gave up on half way, or one from data more than three days old, is not used. The `User-Agent` says what the client is and what it does; a fork sets `LATECUP_USER_AGENT` to its own name.

**Never back in time.** The last server in the list is a mirror a day or two behind. On four runs of 2026-11-29 and 30 it was the only one that answered, and each time the whole feed went back 13 to 37 hours (its data was 18 to 42 hours old). In all four, maps.mail.ru and overpass-api.de had said "busy" once and private.coffee had timed out, and none of them was asked again: the mirror had answered by then and became the server that works. So:

- Each area's run statistics say which OpenStreetMap data its places file was built from: `osm_base` in `ops/stats.json` (`ops/<id>/stats.json` for another area), Overpass's `timestamp_osm_base`.
- An answer from older data is not used for that area. The pull asks the other servers again, after their usual wait, and does not ask the one with the older data for that area again.
- If no server has data as new before the 20 minutes are up, the area keeps its published files, like an area whose pull failed, and the job summary says what data its file is of and what the servers had. The same rule holds for a build from saved pulls (`--osm`, `--osm-dir`), whoever saved them.
- An answer that does not say how old its data is counts as older. One dated later than now is not used at all: its date would hold back every later run.
- Older by a minute is still older. Equal is fine.

Asking again first is the fix; keeping the area is the backstop. What it costs: on a night when only the mirror answers, the run takes the full 20 minutes, and a kept area's new overrides wait for the next run that gets fresh data (the second daily run, or `refresh` started by hand). New York kept still fails the job, and a run that could build no area writes nothing and fails, so somebody hears of it.

A push made by a workflow with the repository's own token starts no other workflow. So a job that commits a record to `visitors/` has to start `refresh` itself: `gh workflow run refresh.yml`, with `-f areas="chicago seattle"` to build only the areas it changed.

## The switches

[`switches.json`](switches.json) holds the two things that are off while New York is the only area:

```json
{
 "chain_layer": false,
 "area_fields": false
}
```

| Switch | `true` means |
|---|---|
| `chain_layer` | Every run builds with [the chain layer](#the-chain-layer), and the weekly store-page pass (`brand`) turns itself off |
| `area_fields` | Every area's manifest entry carries `indie`, `indie_confirmed` and `help` (and `visitors` where the area publishes visitors' hours), and the run writes the help files (`<id>-help.json`) |

The run, the workflows and `tools/confirm_brand.py` read the file; none of them needs an edit. A key it does not know, or a value that is not `true` or `false`, stops the run: a mistyped switch must not pass for "off". `python -m latecup_data.switches` prints what is on.

With both off and New York the only live area, a run writes byte for byte what it wrote before any of this existed. `tools/compare_builds.py` is the check.

## Turning the country on

Two edits, one push to `main`:

1. `"live": true` in the area files that go out (`areas/*.json`).
2. `"chain_layer": true` and `"area_fields": true` in `switches.json`.

Before:

```sh
.venv/bin/python tools/compare_builds.py <the commit that is live> --osm work/osm.json   # New York alone is still what it was
.venv/bin/python -m latecup_data.run --site work/site-us --area all --osm-dir work/pulls --chains atp --area-fields on
tools/released_app_check/run.sh work/site-us                                             # the app that is out takes the manifest
```

After the push, `refresh` runs by itself (the area files and `switches.json` are in its paths). Its summary lists every area with what was built and what was kept. Then `python -m latecup_data.monitor` reads the live site, area by area.

To go back, undo the two edits. The run then lists the live areas only, drops the fields and deletes the help files of the areas it builds. An area that is no longer live leaves the manifest; its files stay on the site until somebody removes them. New York loses about a quarter of its places when the chain layer goes off, which is more than the shrink guard lets through: start `refresh` by hand once with `allow_shrink`.

Not part of it: visitors' hours. An area publishes them once its file says `"visitors": true`, one area at a time, and none does yet. New York's also waits for `min_build` and the app release that knows the `visitors` source.

## Run it locally

```sh
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m latecup_data.run --site work/site --save-osm work/osm.json   # live OSM pull, builds work/site/v1
.venv/bin/python -m latecup_data.run --site work/site --osm work/osm.json        # the same from a saved pull
.venv/bin/python -m latecup_data.run --site work/site-us --area all --save-osm-dir work/pulls   # every area, live pulls
.venv/bin/python -m latecup_data.run --site work/site-us --area all --osm-dir work/pulls --chains atp --area-fields on   # ... from saved pulls, with every switch on
.venv/bin/python -m latecup_data.report work/site-us --us docs/coverage-us.md    # coverage of every area in a site
.venv/bin/python -m latecup_data.switches                                        # what switches.json turns on
.venv/bin/python tools/compare_builds.py main --osm work/osm.json                # New York from this checkout and from main, file by file
.venv/bin/python tools/compare_builds.py main --area chicago --osm work/pulls/chicago.json --site work/gh-pages   # another area, beside New York on a copy of gh-pages
tools/released_app_check/run.sh work/site-us                                     # the first release's own feed code on a built site (needs Flutter and the app's repository)
.venv/bin/python tools/audit_chain_layer.py                                      # the chain layer against our own readings
REPORTS_CSV_URL=… .venv/bin/python -m latecup_data.votes --site work/site        # the votes file (empty without the URL)
.venv/bin/python -m latecup_data.report work/site                                # coverage numbers
.venv/bin/python -m latecup_data.monitor                                         # checks the published feed
tools/publish.sh work/site                                                       # publish by hand (the Action normally does)
```

## Layout

| Path | |
|---|---|
| `areas/`, `latecup_data/areas.py` | The areas: one file each; which are live |
| `switches.json`, `latecup_data/switches.py` | The chain layer and the manifest's new fields: on or off |
| `latecup_data/osm.py` | The Overpass query and pull, per area: which servers, the back-off, the time budget |
| `latecup_data/classify.py`, `chains.py` | What is a café, tea or dessert place; brands and the 5-location chain rule |
| `latecup_data/hours.py` | The strict `opening_hours` parser and the weekly table |
| `latecup_data/geo.py` | Neighbourhood and borough for a point (New York) |
| `latecup_data/atp.py` | The chain layer: All The Places' files, what is refused, stores matched to places |
| `latecup_data/clean.py` | Addresses, phones (E.164), websites, Instagram handles, tags |
| `latecup_data/build.py` | Dedupe, which source wins, the feed, the to-confirm list and the help list |
| `latecup_data/validate.py` | The format-1 contract as code |
| `latecup_data/run.py`, `monitor.py`, `report.py` | One pipeline run; the staleness check; the coverage report |
| `latecup_data/votes.py` | The hourly count of visitor confirmations, ratings, wrong-hours reports and visitors' own hours |
| `latecup_data/counts.py`, `onsale.py` | The counts file (`ops/reports.json`); the quarantine rule that ends the hour an app is on sale |
| `latecup_data/visitors.py`, `ledger.py` | The rules for visitors' hours; the commit and push of `visitors/` |
| `latecup_data/confirm.py`, `tools/` | Reading a shop's own site for its hours; hand tools; `tools/audit_chain_layer.py` |
| `overrides/`, `additions/` | Hours we confirmed; places we added (New York's in the folder, another area's in `<area id>/`) |
| `visitors/` | Hours that visitors agreed on, written by the hourly job and by nothing else (the folder appears with the first record) |
| `quarantine.json`, `report.json`, `handled.json` | Vote periods that are never counted; the manifest's report endpoint; when the desk last read the report sheet |
| `data/` | Neighbourhood polygons; the cache of looked-up street addresses |
| `styles/` | The dark and light MapLibre styles |
