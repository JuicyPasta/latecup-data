"""The counts file (ops/reports.json): what visitors sent through the report
form, per day, area, kind and platform, and what waits for the hours desk.
Rows go through the real count (votes.tally); install ids are made up and
nothing is posted anywhere."""
import json
import re
from pathlib import Path

import pytest

from latecup_data import counts, hours as H, visitors as V, votes

OSM = H.parse("Mo-Th 08:00-23:00; Fr-Sa 08:00-01:00; Su 09:00-22:00")
EARLIER = H.parse("Mo-Th 08:00-23:00; Fr-Sa 08:00-23:00; Su 09:00-22:00")
HH = H.table_hash(OSM)
NOW = "2026-12-10T17:00:00Z"
HEADER = "timestamp,type,place_id,note,platform"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
MARKS = {"notcafe": "2026-12-09T12:00:00Z", "other": "2026-12-09T12:00:00Z", "city": "2026-12-09T12:00:00Z"}


def iid(n):
    return f"{n:08x}-0000-4000-8000-{n:012x}"


def place(pid, name, lat, lon):
    return {"id": pid, "name": name, "lat": lat, "lon": lon, "addr": "1 Example St", "cat": "coffee", "chain": None,
            "hours": OSM, "src": "osm", "checked": None, "hh": HH}


@pytest.fixture
def site(tmp_path):
    root = tmp_path / "site"
    v1 = root / "v1"
    v1.mkdir(parents=True)
    for area, places in (("nyc", [place("n1", "Carmine Coffee", 40.73, -73.99), place("n2", "Third Place", 40.75, -73.98)]),
                         ("chicago", [place("n1001", "Loop Owl", 41.88, -87.63)])):
        (v1 / f"{area}.json").write_text(json.dumps({"format": 1, "city": area, "places": places}))
        ops = root / "ops" if area == "nyc" else root / "ops" / area
        ops.mkdir(parents=True, exist_ok=True)
        (ops / "hh-since.json").write_text(json.dumps({p["id"]: [HH, "2026-08-01T00:00:00Z"] for p in places}))
    (v1 / "chicago-help.json").write_text(json.dumps({"places": [{"id": "n2001", "name": "No Hours", "lat": 41.95,
                                                                  "lon": -87.7, "cat": "coffee"}]}))
    (v1 / "manifest.json").write_text(json.dumps({"cities": [
        {"id": "nyc", "tz": "America/New_York", "places": "nyc.json", "votes": "nyc-votes.json",
         "bbox": [-74.26, 40.49, -73.69, 40.92], "center": [40.7359, -73.9911]},
        {"id": "chicago", "tz": "America/Chicago", "places": "chicago.json", "votes": "chicago-votes.json",
         "bbox": [-88.05, 41.6, -87.5, 42.15], "center": [41.8781, -87.6298],
         "help": {"file": "chicago-help.json", "sha256": "0" * 64, "bytes": 1, "count": 1}}]}))
    return root


def handled_file(tmp_path, marks=MARKS):
    path = tmp_path / "handled.json"
    path.write_text(json.dumps({"about": "the desk's last read of the sheet", "handled": marks}))
    return path


def nine(when, platform, n):
    """One row of each of the nine kinds, from one install of one platform."""
    return [f"{when},attest,n1,v=1;iid={iid(n)};hh={HH},{platform}",
            f"{when},rate,n1,v=1;iid={iid(n)};stars=4,{platform}",
            f"{when},hours,n2,,{platform}",
            f"{when},closed,n1001,,{platform}",
            f"{when},fix,n1001,\"v=2;iid={iid(n)};hh={HH};t={V.encode(EARLIER)}\",{platform}",
            f"{when},add,,\"v=2;iid={iid(n)};ll=41.88001,-87.62001;c=coffee;t={V.encode(OSM)}\",{platform}",
            f"{when},notcafe,n2,,{platform}",
            f"{when},other,n1001,,{platform}",
            f"{when},city,,,{platform}"]


ROWS = [HEADER,
        *nine("2026-12-09 10:00:00", "ios", 1), *nine("2026-12-09 10:00:00", "web", 2),
        *nine("2026-12-09 10:00:00", "android", 3),          # quarantined (the rule below): not counted
        *nine("2026-12-08 10:00:00", "android", 4),          # the day before the rule: counted
        # 00:30 in New York is 23:30 the day before in Chicago: the area's own date
        "2026-12-10 00:30:00,hours,n1001,,ios",
        # malformed: still counted under their kind, with no area and the sheet's date
        "2026-12-09 10:00:00,attest,n1,v=1;iid=not-an-install;hh=x,ios",
        f"2026-12-09 10:00:00,rate,n1,v=1;iid={iid(5)};stars=9,web",
        "2026-12-09 10:00:00,fix,n1001,v=2;garbage,ios",
        "2026-12-09 10:00:00,add,,v=2;garbage,ios",
        f"2026-12-09 10:00:00,add,n1,\"v=2;iid={iid(6)};ll=41.88001,-87.62001;c=coffee;t={V.encode(OSM)}\",ios",
        # a place in no area, and a place only in Chicago's help file
        "2026-12-09 10:00:00,hours,n999,,web",
        "2026-12-09 10:00:00,notcafe,n2001,,web",
        # not counted: an unknown type, the sheet's test type and place, no platform, no time, the future
        "2026-12-09 10:00:00,bogus,n1,,ios",
        "2026-12-09 10:00:00,test,,,ios",
        f"2026-12-09 10:00:00,attest,test,v=1;iid={iid(7)};hh={HH},ios",
        "2026-12-09 10:00:00,hours,n2,,",
        "soon,hours,n2,,ios",
        "2026-12-11 10:00:00,hours,n2,,ios",
        # older than the 60 days kept (still a report on the recheck list)
        "2026-10-10 10:00:00,hours,n2,,ios"]
RULES = votes.parse_quarantine({"rules": [{"platform": "android", "from": "2026-12-09", "until": "2026-12-09",
                                           "why": "a test window"}]})


def tally(site, rows, handled, now=NOW, log=None):
    lines = []
    result = votes.tally(site, "\n".join(rows), now=now, log=(log or lines.append), rules=RULES, allow=lambda a: False,
                         reports=True, handled=handled)
    return result, json.loads((site / "ops" / "reports.json").read_text()), lines


def day(d, metro, kind, ios=0, android=0, web=0):
    return {"day": d, "metro": metro, "kind": kind, "ios": ios, "android": android, "web": web}


def test_every_kind_from_every_platform_is_counted_by_day_area_and_platform(site, tmp_path):
    result, doc, lines = tally(site, ROWS, handled_file(tmp_path))
    assert result.problems == () and result.reports is True
    assert {k: doc[k] for k in ("format", "generated", "window_days", "kinds", "platforms")} == {
        "format": 1, "generated": NOW, "window_days": 60, "kinds": list(counts.KINDS), "platforms": ["ios", "android", "web"]}
    assert counts.KINDS == ("attest", "rate", "hours", "closed", "fix", "add", "notcafe", "other", "city")
    assert isinstance(doc["about"], str) and doc["about"]
    assert doc["days"] == [
        # 2026-12-08: the Android rows before the rule
        day("2026-12-08", "chicago", "closed", android=1), day("2026-12-08", "chicago", "fix", android=1),
        day("2026-12-08", "chicago", "add", android=1), day("2026-12-08", "chicago", "other", android=1),
        day("2026-12-08", "nyc", "attest", android=1), day("2026-12-08", "nyc", "rate", android=1),
        day("2026-12-08", "nyc", "hours", android=1), day("2026-12-08", "nyc", "notcafe", android=1),
        day("2026-12-08", None, "city", android=1),
        # 2026-12-09: iOS and the web (Android quarantined), and Chicago's 23:30 report
        day("2026-12-09", "chicago", "hours", ios=1), day("2026-12-09", "chicago", "closed", ios=1, web=1),
        day("2026-12-09", "chicago", "fix", ios=1, web=1), day("2026-12-09", "chicago", "add", ios=1, web=1),
        day("2026-12-09", "chicago", "notcafe", web=1), day("2026-12-09", "chicago", "other", ios=1, web=1),
        day("2026-12-09", "nyc", "attest", ios=1, web=1), day("2026-12-09", "nyc", "rate", ios=1, web=1),
        day("2026-12-09", "nyc", "hours", ios=1, web=1), day("2026-12-09", "nyc", "notcafe", ios=1, web=1),
        day("2026-12-09", None, "attest", ios=1), day("2026-12-09", None, "rate", web=1),
        day("2026-12-09", None, "hours", web=1), day("2026-12-09", None, "fix", ios=1),
        day("2026-12-09", None, "add", ios=2), day("2026-12-09", None, "city", ios=1, web=1)]
    assert doc["waiting"] == {
        # n2 (New York) has reports since 2026-10-10; n1001 (Chicago) since 2026-12-08
        "recheck": {"n": 2, "oldest": "2026-10-10", "metros": {"nyc": 1, "chicago": 1}},
        # Chicago does not publish visitors' hours: the fix waits for the desk
        "proposals": {"n": 1, "oldest": "2026-12-09", "metros": {"chicago": 1}},
        "adds": {"n": 1, "oldest": "2026-12-09", "metros": {"chicago": 1}},
        # after the marks: the 2026-12-09 rows of iOS and the web (the help file's café is Chicago's)
        "notcafe": {"n": 3, "oldest": "2026-12-09", "metros": {"nyc": 2, "chicago": 1}},
        "other": {"n": 2, "oldest": "2026-12-09", "metros": {"chicago": 2}},
        "city": {"n": 2, "oldest": "2026-12-09", "metros": {}}}
    assert doc["handled"] == MARKS
    text = (site / "ops" / "reports.json").read_text()
    assert not UUID.search(text) and "iid" not in text and "Loop Owl" not in text and "Carmine" not in text
    assert not any(UUID.search(line) for line in lines)


def test_rows_before_the_window_are_left_out(site, tmp_path):
    rows = [HEADER, "2026-10-12 10:00:00,hours,n2,,ios",       # 59 days before 12-10: the window's first day
            "2026-10-11 23:00:00,hours,n2,,ios",                 # 60 days before: out
            "2026-12-10 11:00:00,city,,,web"]
    _result, doc, _lines = tally(site, rows, handled_file(tmp_path))
    assert doc["days"] == [day("2026-10-12", "nyc", "hours", ios=1), day("2026-12-10", None, "city", web=1)]
    assert doc["waiting"]["recheck"] == {"n": 1, "oldest": "2026-10-11", "metros": {"nyc": 1}}


@pytest.mark.parametrize("content", [None, "not json", '{"handled": []}', '{"about": "x"}'])
def test_without_the_desks_marks_every_row_of_those_kinds_waits(site, tmp_path, content):
    path = tmp_path / "handled.json"
    if content is not None:
        path.write_text(content)
    result, doc, lines = tally(site, ROWS, path)
    assert result.problems == ()                                         # said in the log, never a failure
    assert doc["handled"] == {"notcafe": None, "other": None, "city": None}
    assert {k: doc["waiting"][k]["n"] for k in ("notcafe", "other", "city")} == {"notcafe": 4, "other": 3, "city": 3}
    assert doc["waiting"]["city"]["oldest"] == "2026-12-08"
    assert any(line.startswith("::warning::handled.json") for line in lines)


def test_one_broken_mark_leaves_the_others(site, tmp_path):
    result, doc, lines = tally(site, ROWS, handled_file(tmp_path, dict(MARKS, other="yesterday", city="2026-12-09T07:00:00-05:00")))
    assert doc["handled"] == {"notcafe": MARKS["notcafe"], "other": None, "city": "2026-12-09T12:00:00Z"}
    assert {k: doc["waiting"][k]["n"] for k in ("notcafe", "other", "city")} == {"notcafe": 3, "other": 3, "city": 2}
    assert any("other" in line for line in lines if line.startswith("::warning::handled.json"))


def test_the_desk_lists_count_as_published(site):
    # what the lists say: only proposals that wait for the desk, every add group (`more` included)
    (site / "ops" / "adds.json").write_text(json.dumps({"generated": NOW, "more": 3, "adds": [
        {"lat": 40.7, "lon": -73.9, "area": "nyc", "date": "2026-11-30", "n": 1, "web": 0},
        {"lat": 10.0, "lon": 10.0, "area": None, "date": "2026-11-20", "n": 0, "web": 1}]}))
    (site / "ops" / "chicago" / "proposals.json").write_text(json.dumps({"generated": NOW, "places": [
        {"id": "n1001", "waiting": "the desk", "tables": [{"n": 2, "date": "2026-12-01"}, {"n": 1, "date": "2026-11-28"}],
         "latest": "2026-12-01"},
        {"id": "n1002", "waiting": "1 more install", "tables": [{"n": 1, "date": "2026-11-01"}], "latest": "2026-11-01"},
        {"id": "n1003", "waiting": "the desk", "tables": [], "latest": "2026-11-29"},
        "not an entry", {"waiting": "the desk", "tables": "nope", "latest": 7}]}))
    (site / "ops" / "proposals.json").write_text("not json")
    assert counts.listed(site, ["nyc", "chicago", "austin"]) == {
        "proposals": {"n": 3, "oldest": "2026-11-28", "metros": {"chicago": 3}},
        "adds": {"n": 5, "oldest": "2026-11-20", "metros": {"nyc": 1}}}
    # no lists at all: nothing waits
    for path in (site / "ops" / "adds.json", site / "ops" / "chicago" / "proposals.json"):
        path.unlink()
    assert counts.listed(site, ["nyc", "chicago"]) == {"proposals": {"n": 0, "oldest": None, "metros": {}},
                                                       "adds": {"n": 0, "oldest": None, "metros": {}}}


def test_the_hourly_job_publishes_the_counts_every_run(site, tmp_path, monkeypatch):
    out = tmp_path / "github-output"
    monkeypatch.setenv("REPORTS_CSV_URL", "https://docs.example/secret-address/pub?output=csv")
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setattr(votes.http, "get", lambda url, **_: "\n".join(ROWS).encode())
    monkeypatch.setattr(votes, "load_quarantine", lambda path=None: [])
    for now in ("2026-12-10T17:37:00Z", "2026-12-10T18:37:00Z"):
        monkeypatch.setattr(votes, "now_iso", lambda: now)
        out.write_text("")
        assert votes.main(["--site", str(site)]) == 0
        doc = json.loads((site / "ops" / "reports.json").read_text())
        assert doc["generated"] == now
        assert "changed=true" in out.read_text().splitlines()           # published, even with the same counts
    assert json.loads((site / "v1" / "nyc-votes.json").read_text())["generated"] == "2026-12-10T17:37:00Z"


def test_a_failure_in_the_counts_never_stops_the_votes(site, tmp_path, monkeypatch):
    def boom(*args, **kw):
        raise KeyError("x")
    monkeypatch.setattr(counts, "build", boom)
    result = votes.tally(site, "\n".join(ROWS), now=NOW, log=lambda *_: None, rules=RULES, allow=lambda a: False,
                         reports=True, handled=handled_file(tmp_path))
    assert [p.split(":")[0] for p in result.problems] == ["the counts file"] and result.reports is False
    assert not (site / "ops" / "reports.json").exists()
    assert json.loads((site / "v1" / "nyc-votes.json").read_text())["votes"]["n1"]["stars"] == [4.0, 3]


def test_the_repository_has_the_desks_marks():
    marks = counts.load_handled(votes.ROOT / "handled.json", log=lambda line: pytest.fail(line))
    assert set(marks) == {"notcafe", "other", "city"} and all(marks.values())


@pytest.mark.parametrize("stamp", ["9999-12-31 23:00:00", "0001-01-01 00:00:00", "0001-01-01T00:00:00+14:00"])
def test_a_time_at_either_end_of_the_calendar_is_not_a_time(site, tmp_path, stamp):
    # the sheet writes the form's own time, but every field is read as hostile: such a row is skipped, never
    # fatal (the zone of an area further west would take it off the calendar)
    assert votes.parse_time(stamp, votes.ZoneInfo("America/New_York")) is None
    rows = [HEADER, f"{stamp},hours,n1001,,ios", f"{stamp},city,,,web", "2999-01-01 00:00:00,city,,,web",
            "2026-12-09 10:00:00,city,,,web"]
    result, doc, _lines = tally(site, rows, handled_file(tmp_path))
    assert result.problems == () and doc["days"] == [day("2026-12-09", None, "city", web=1)]
