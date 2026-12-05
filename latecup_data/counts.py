"""What visitors send through the report form, counted -> ops/reports.json.

Latecup has no analytics, by its own rule: the rows of the report form are
its product analytics and its support inbox. The hourly votes step
(votes.tally(..., reports=True)) writes this file on every run: per day,
area, kind and platform, how many rows came in, and what waits for the hours
desk. Counts only: no row, note, install id, café name or city name.

A row "came in" when its time can be read, its type is one of the nine
(KINDS), it came from the app or the web map (the `platform` column says
ios, android or web), it is not a test row (place id `test`), it is not
quarantined (quarantine.json) and it is not from the future. It is counted
before the per-install daily limit and the dedupe of the votes files, so a
count is what was sent. A row whose note does not parse, or whose place is
in no area, still counts under its type, with no area (metro null) and the
report sheet's date.

handled.json (the repository root, written by the hours desk by hand) says
when the desk last read the notcafe, other and city rows: a row of those
kinds waits while it is newer than its kind's mark. Without a valid mark,
every row of that kind waits (the safe side), and the run says so in its
log without failing.
"""
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import areas as A, visitors, votes
from .run import ROOT

FORMAT = 1
KINDS = ("attest", "rate", "hours", "closed", "fix", "add", "notcafe", "other", "city")
HANDLED = ("notcafe", "other", "city")
WINDOW_DAYS = 60
ABOUT = ("What visitors sent through Latecup's report form, counted per day, area, kind and platform, and what "
         "waits for the hours desk. Counts only: no rows, notes, install ids, café names or city names.")
_NOTES = ("attest", "rate", "fix", "add")


def load_handled(path=None, log=print):
    """handled.json -> {kind: the desk's mark (aware UTC datetime) or None}
    for notcafe, other and city. A missing or broken file, or a mark that is
    not an instant with its zone, is None (every row of that kind waits),
    said in the log as a warning."""
    path = Path(path or ROOT / "handled.json")
    try:
        marks = json.loads(path.read_text())["handled"]
        if not isinstance(marks, dict):
            raise TypeError
    except (OSError, ValueError, KeyError, TypeError):
        log("::warning::handled.json is missing or is not {\"handled\": {...}}: every notcafe, other and city row "
            "waits for the desk")
        return dict.fromkeys(HANDLED)
    out, bad = {}, []
    for kind in HANDLED:
        value, mark = marks.get(kind), None
        if isinstance(value, str):
            try:
                mark = datetime.fromisoformat(value)
            except ValueError:
                mark = None
        if mark is None or mark.tzinfo is None:
            bad.append(kind)
            mark = None
        out[kind] = mark.astimezone(timezone.utc) if mark else None
    if bad:
        log(f"::warning::handled.json has no valid mark (an instant with its zone) for {', '.join(bad)}: every row "
            f"of that kind waits for the desk")
    return out


def read(text, tz):
    """The reports CSV -> [(time, type, place id, note, platform)] for every
    row that can come in: a time, one of the nine types, a platform, not a
    test row. The note is only looked at to tell a row that parses from one
    that does not; nothing of it is kept in the file."""
    return [(when, kind, pid, note, platform) for when, kind, pid, note, platform in votes.csv_rows(text, tz)
            if when is not None and kind in KINDS and platform and pid != "test"]


def _area(row, areas, places):
    """The area a row belongs to, or None: a city request, a malformed row,
    or a place (an add's pin) in no area."""
    _when, kind, pid, note, _platform = row
    if kind == "city":
        return None
    if kind in _NOTES:
        f = votes.parse_fields(kind, pid, note)
        if f is None:
            return None
        if kind == "add":
            return visitors.area_of(f["lat"], f["lon"], [a for a in areas if a.get("bbox") and a.get("center")])
    return places.get(pid)


def _waiting():
    return {"n": 0, "oldest": None, "metros": Counter()}


def _wait(entry, metro, day):
    entry["n"] += 1
    if isinstance(day, str) and len(day) == 10 and (entry["oldest"] is None or day < entry["oldest"]):
        entry["oldest"] = day
    if metro is not None:
        entry["metros"][metro] += 1


def _done(entry):
    return {"n": entry["n"], "oldest": entry["oldest"], "metros": dict(sorted(entry["metros"].items()))}


def listed(site, area_ids):
    """What waits on the desk's own lists, as they are published: the
    proposals whose `waiting` is "the desk" (an area's
    ops[/<id>]/proposals.json), dated by their oldest table (a flag from the
    web only: by its `latest`), and every café of ops/adds.json, dated by its
    newest row, `more` (the ones the list leaves out) counted in `n`.
    -> {"proposals": {...}, "adds": {...}}"""
    proposals, adds = _waiting(), _waiting()
    for area_id in area_ids:
        try:
            entries = json.loads((A.ops_dir(site, area_id) / "proposals.json").read_text())["places"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        for e in entries if isinstance(entries, list) else []:
            if not isinstance(e, dict) or e.get("waiting") != "the desk":
                continue
            tables = e.get("tables") if isinstance(e.get("tables"), list) else []
            days = [t.get("date") for t in tables if isinstance(t, dict)] + [e.get("latest")]
            days = [d for d in days if isinstance(d, str) and len(d) == 10]
            _wait(proposals, area_id, min(days) if days else None)
    try:
        doc = json.loads((Path(site) / "ops" / "adds.json").read_text())
        groups, more = doc["adds"], doc.get("more", 0)
    except (OSError, ValueError, KeyError, TypeError):
        groups, more = [], 0
    for g in groups if isinstance(groups, list) else []:
        if isinstance(g, dict):
            _wait(adds, g.get("area") if isinstance(g.get("area"), str) else None, g.get("date"))
    if isinstance(more, int) and not isinstance(more, bool) and more > 0:
        adds["n"] += more
    return {"proposals": _done(proposals), "adds": _done(adds)}


def build(rows, areas, helped, *, now, sheet_tz, marks, recheck, listed):
    """The counts file.

    rows: what came in (read()), quarantined rows already left out.
    areas: the votes step's areas ({"id", "tz" (a tzinfo), "places", "bbox", "center"}).
    helped: {area id: ids of its help file's cafés}; a row about one of them is that area's.
    now: the run's time (aware); marks: load_handled(); recheck: {area id: {place id:
    the day of its oldest report that counts}}; listed: listed().
    """
    places = {}
    for a in areas:
        for pid in list(a["places"]) + sorted(helped.get(a["id"], ())):
            places.setdefault(pid, a)
    counted = defaultdict(Counter)
    waits = {kind: _waiting() for kind in HANDLED}
    for row in rows:
        when, kind, _pid, _note, platform = row
        if when > now + timedelta(minutes=10):
            continue                                    # nothing from the future
        area = _area(row, areas, places)
        zone = area["tz"] if area else sheet_tz
        day = when.astimezone(zone).date()
        metro = area["id"] if area else None
        if day > now.astimezone(zone).date() - timedelta(days=WINDOW_DAYS):
            counted[(day.isoformat(), metro, kind)][platform] += 1
        if kind in HANDLED and (marks.get(kind) is None or when > marks[kind]):
            _wait(waits[kind], metro if kind != "city" else None, day.isoformat())
    days = [{"day": day, "metro": metro, "kind": kind, **{p: counted[(day, metro, kind)][p] for p in votes.PLATFORMS}}
            for day, metro, kind in sorted(counted, key=lambda k: (k[0], k[1] is None, k[1] or "", KINDS.index(k[2])))]
    rc = _waiting()
    for area_id, firsts in recheck.items():
        for day in firsts.values():
            _wait(rc, area_id, day)
    waiting = {"recheck": _done(rc), "proposals": listed["proposals"], "adds": listed["adds"],
               **{kind: _done(waits[kind]) for kind in HANDLED}}
    return {"format": FORMAT, "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "about": ABOUT,
            "window_days": WINDOW_DAYS, "kinds": list(KINDS), "platforms": list(votes.PLATFORMS), "days": days,
            "waiting": waiting,
            "handled": {kind: marks[kind].strftime("%Y-%m-%dT%H:%M:%SZ") if marks.get(kind) else None
                        for kind in HANDLED}}
