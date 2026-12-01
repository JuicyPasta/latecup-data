"""The feed never goes back in time.

On 2026-11-30 at 23:22Z the `refresh` run got HTTP 504 from maps.mail.ru and
502 from overpass-api.de, the next server timed out, and the last one, a
mirror fed from a daily extract, answered with data of 2026-11-29 21:21Z. The
run before had published data of 2026-11-30 22:38Z, so every area was built
from data a day older than what was live. Three runs earlier that weekend did
the same, going back 13 to 37 hours. Now each area's run statistics say which
data its file was built from (`osm_base`); the pull asks the other servers
when an answer is older, and an area that can only get older data keeps its
published files.

No test touches the network.
"""
import json
from datetime import datetime, timezone

import pytest

from latecup_data import areas as A, build as B, osm, run

NYC, CHICAGO, SEATTLE = A.get("nyc"), A.get("chicago"), A.get("seattle")
MAIL, DE, COFFEE, DRESEL = ("https://maps.mail.ru/osm/tools/overpass/api/interpreter",
                            "https://overpass-api.de/api/interpreter",
                            "https://overpass.private.coffee/api/interpreter",
                            "https://ovp.dresel.systems/api-na/interpreter")
NOW = datetime(2026, 11, 30, 23, 22, tzinfo=timezone.utc)
OLD, BUILT, NEW = "2026-11-29T21:21:19Z", "2026-11-30T22:38:35Z", "2026-11-30T23:21:40Z"
DAY1, DAY2 = "2026-11-30T22:44:00Z", "2026-11-30T23:22:00Z"


# ---------------------------------------------------------------- servers that answer by a rule

def node(i, lat, lon, name="Cafe", hours="Mo-Su 08:00-23:00"):
    return {"type": "node", "id": i, "lat": lat, "lon": lon,
            "tags": {"amenity": "cafe", "name": f"{name} {i}", "addr:housenumber": str(i), "addr:street": "Main Street",
                     "opening_hours": hours}}


def nyc(n):
    return [node(i, 40.7301 + i * 0.0002, -74.0027, "Late Cafe") for i in range(1, n + 1)]


def chicago(n):
    return [node(i, 41.8781 + (i - 1000) * 0.0002, -87.6298, "Loop Cafe") for i in range(1001, 1001 + n)]


def seattle(n):
    return [node(i, 47.6062 + (i - 5000) * 0.0002, -122.3321, "Pike Cafe") for i in range(5001, 5001 + n)]


ELEMENTS = {"nyc": nyc(3), "chicago": chicago(3), "seattle": seattle(2)}


def doc(elements, base):
    return {"version": 0.6, "generator": "Overpass API", "osm3s": {"timestamp_osm_base": base}, "elements": elements}


def answer(ids, base):
    return doc([e for i in ids for e in ELEMENTS[i]], base)


class World:
    """Servers that answer by a rule, a clock that only moves when somebody waits."""

    def __init__(self, rule):
        self.rule, self.t, self.asked, self.slept, self.logged = rule, 0.0, [], [], []

    def clock(self):
        return self.t

    def sleep(self, seconds):
        assert seconds > 0
        self.slept.append(seconds)
        self.t += seconds

    def ask(self, url, text, timeout):
        ids = [a.id for a in A.load() if (f"(area.{a.id})" in text or osm._filter(a) in text)]
        self.asked.append((round(self.t), url, ids))
        out = self.rule(url, ids, self, sum(1 for _t, u, _i in self.asked if u == url))
        self.t += 1
        if isinstance(out, Exception):
            raise out
        return out

    def pull(self, areas, floors=None, budget=1200, instances=(MAIL, DE, COFFEE, DRESEL)):
        return osm.pull(areas, ask=self.ask, instances=instances, budget=budget, clock=self.clock, sleep=self.sleep,
                        now=NOW, log=self.logged.append, floors=floors)

    def servers(self):
        return [osm._host(url) for _t, url, _ids in self.asked]


def the_night_of_the_30th(url, ids, world, n):
    """What the 23:22Z run met: the first two servers busy once, the third hanging, the mirror a day behind."""
    if url == MAIL:
        return IOError(f"POST failed: {url}: HTTP 504") if n == 1 else answer(ids, NEW)
    if url == DE:
        return IOError(f"POST failed: {url}: HTTP 502") if n == 1 else answer(ids, NEW)
    if url == COFFEE:
        world.t += 119
        return IOError("Read timed out. (read timeout=120)")
    return answer(ids, OLD)


EVERY = {"nyc": BUILT, "chicago": BUILT, "seattle": BUILT}


# ---------------------------------------------------------------- what is older

@pytest.mark.parametrize("base,floor,is_older", [
    (OLD, BUILT, True),
    (BUILT, BUILT, False),                                 # the same data is not older
    (NEW, BUILT, False),
    (OLD, None, False),                                    # never built: nothing to be older than
    (OLD, "not a time", False),
    (None, BUILT, True),                                   # does not say: cannot show it is not older
    ("yesterday", BUILT, True),
])
def test_older(base, floor, is_older):
    assert osm.older(base, floor) is is_older


def test_the_data_a_pull_is_of():
    assert osm.data_of(doc([], BUILT)) == BUILT
    assert osm.data_of({"elements": []}) is None and osm.data_of({"osm3s": "x", "elements": []}) is None
    assert osm.data_of({"osm3s": {"timestamp_osm_base": "soon"}}) is None and osm.data_of([]) is None


def test_data_dated_later_than_now_is_not_used():
    # a server whose clock is wrong would otherwise hold back every later pull of every area it answered for
    with pytest.raises(IOError, match="later than now"):
        osm.usable(doc([], "2026-12-02T00:00:00Z"), NOW)
    osm.usable(doc([], "2026-11-30T23:50:00Z"), NOW)      # a server's clock a little ahead is still fine


# ---------------------------------------------------------------- the pull asks the others first

def test_the_night_of_the_30th_without_the_floors_went_a_day_back():
    # how it was: the mirror answered, became the server that works, and got every request after that
    w = World(the_night_of_the_30th)
    docs, failed = w.pull([NYC, CHICAGO, SEATTLE])
    assert failed == {} and {osm.data_of(d) for d in docs.values()} == {OLD}


def test_the_night_of_the_30th_with_the_floors_asks_the_busy_servers_again():
    w = World(the_night_of_the_30th)
    docs, failed = w.pull([NYC, CHICAGO, SEATTLE], floors=EVERY)
    assert failed == {} and {k: osm.data_of(d) for k, d in docs.items()} == dict.fromkeys(EVERY, NEW)
    assert [len(docs[k]["elements"]) for k in ("nyc", "chicago", "seattle")] == [3, 3, 2]
    # the mirror was asked once: its answer said how old its data is, so nobody asked it again
    assert w.servers().count("ovp.dresel.systems") == 1
    assert any(line.startswith("Overpass: ovp.dresel.systems: not used for ") and f"older than the data of {BUILT}"
               in line for line in w.logged)
    assert w.t < 5 * 60                                    # the first two servers were back after their first wait


def test_when_only_older_data_can_be_had_each_area_is_handed_back_with_the_reason():
    def rule(url, ids, world, n):
        return answer(ids, OLD) if url == DRESEL else IOError(f"POST failed: {url}: HTTP 502")
    w = World(rule)
    docs, failed = w.pull([NYC, CHICAGO, SEATTLE], floors=EVERY)
    assert docs == {} and set(failed) == set(EVERY)
    for why in failed.values():
        assert why.startswith(f"no Overpass server answered in 20 min with data as new as its published file's "
                              f"({BUILT}): ovp.dresel.systems has data of {OLD} (the last: ")
        assert "HTTP 502" in why
    # the busy servers were asked again and again, the mirror once
    assert w.servers().count("ovp.dresel.systems") == 1 and w.servers().count("maps.mail.ru") >= 4
    assert w.t <= 1200 + osm.LONGEST_WAIT


def test_when_every_server_has_only_older_data_the_pull_ends_at_once():
    def rule(url, ids, world, n):
        return answer(ids, "2026-11-30T20:00:00Z" if url == DE else OLD)
    w = World(rule)
    docs, failed = w.pull([NYC, CHICAGO], floors=EVERY)
    assert docs == {} and set(failed) == {"nyc", "chicago"}
    # the newest of what was offered is the one named
    assert failed["nyc"] == (f"no Overpass server has data as new as its published file's ({BUILT}): "
                             "overpass-api.de has data of 2026-11-30T20:00:00Z")
    assert sorted(w.servers()) == sorted(["maps.mail.ru", "overpass-api.de", "overpass.private.coffee",
                                          "ovp.dresel.systems"])
    assert w.t < 60


def test_older_data_is_still_data_for_an_area_it_is_not_older_for():
    # Seattle was never built (or before the statistics said), Chicago was built from newer data than the answer
    w = World(lambda url, ids, world, n: answer(ids, OLD) if url == MAIL else answer(ids, NEW))
    docs, failed = w.pull([CHICAGO, SEATTLE], floors={"chicago": BUILT})
    assert failed == {} and osm.data_of(docs["seattle"]) == OLD and osm.data_of(docs["chicago"]) == NEW
    assert [(osm._host(url), ids) for _t, url, ids in w.asked] == [("maps.mail.ru", ["chicago", "seattle"]),
                                                                   ("overpass-api.de", ["chicago"])]
    # the same data as before, or a floor older than the answer, is fine
    w = World(lambda url, ids, world, n: answer(ids, BUILT))
    assert w.pull([CHICAGO], floors={"chicago": BUILT})[1] == {}
    assert w.pull([CHICAGO], floors={"chicago": OLD})[1] == {}


def test_an_answer_that_does_not_say_how_old_its_data_is_is_not_used_over_a_floor():
    w = World(lambda url, ids, world, n: {"elements": ELEMENTS["chicago"]} if url == MAIL else answer(ids, NEW))
    docs, failed = w.pull([CHICAGO], floors={"chicago": BUILT})
    assert failed == {} and osm.data_of(docs["chicago"]) == NEW and w.servers() == ["maps.mail.ru", "overpass-api.de"]
    # with no floor it is used, as it always was
    w = World(lambda url, ids, world, n: {"elements": ELEMENTS["chicago"]})
    assert w.pull([CHICAGO])[1] == {}


def test_halves_of_a_request_keep_what_the_old_server_said():
    # six rectangles at once: the mirror is a day behind for all of them, the others refuse anything larger than one
    boxes = [a for a in A.load() if a.id != "nyc"][:6]
    floors = {a.id: BUILT for a in boxes}

    def rule(url, ids, world, n):
        if url == DRESEL:
            return doc([node(9000 + k, *A.get(i).center) for k, i in enumerate(ids)], OLD)
        if len(ids) > 1:
            return IOError("HTTP 403")
        return doc([node(9000, *A.get(ids[0]).center)], NEW)
    w = World(rule)
    docs, failed = w.pull(boxes, floors=floors)
    assert failed == {} and {osm.data_of(d) for d in docs.values()} == {NEW} and len(docs) == 6
    assert w.servers().count("ovp.dresel.systems") == 1


# ---------------------------------------------------------------- the run keeps an area whose pull is older

@pytest.fixture
def bare(monkeypatch):
    monkeypatch.setattr(B, "load_overrides", lambda **_: {})
    monkeypatch.setattr(B, "load_additions", lambda **_: [])
    monkeypatch.setattr(run, "load_report", lambda: None)


def snapshot(site):
    return {str(p.relative_to(site)): p.read_bytes() for p in sorted(site.rglob("*")) if p.is_file()}


def stats(site, area_id):
    return json.loads((A.ops_dir(site, area_id) / "stats.json").read_text())


def first_run(site, base=BUILT):
    return run.make({"nyc": nyc(10), "chicago": chicago(10), "seattle": seattle(10)}, site,
                    areas=[NYC, CHICAGO, SEATTLE], now=DAY1, log=lambda *_: None,
                    bases={"nyc": base, "chicago": base, "seattle": base})


def test_each_area_says_which_data_its_file_was_built_from(tmp_path, bare):
    site = tmp_path / "site"
    first_run(site)
    for area_id in ("nyc", "chicago", "seattle"):
        assert list(stats(site, area_id))[:2] == ["generated", "osm_base"] and stats(site, area_id)["osm_base"] == BUILT
        assert run.built_from(site, area_id) == BUILT
    # a pull that does not say leaves the statistics as they always were
    run.make(nyc(10), tmp_path / "plain", now=DAY1, log=lambda *_: None)
    assert "osm_base" not in stats(tmp_path / "plain", "nyc") and run.built_from(tmp_path / "plain", "nyc") is None
    assert run.built_from(tmp_path / "nowhere", "nyc") is None


def test_an_area_whose_pull_is_older_keeps_its_files_and_the_others_go_on(tmp_path, bare):
    site = tmp_path / "site"
    m1 = first_run(site)
    before = snapshot(site)
    problems, logged = {}, []
    m2 = run.make({"nyc": nyc(11), "chicago": chicago(11), "seattle": seattle(11)}, site,
                  areas=[NYC, CHICAGO, SEATTLE], now=DAY2, problems=problems, log=logged.append,
                  bases={"nyc": NEW, "chicago": OLD, "seattle": BUILT})
    assert problems == {"chicago": f"the pull is of OpenStreetMap data of {OLD}, older than its published file's "
                                   f"({BUILT})"}
    after = snapshot(site)
    for name in ("v1/chicago.json", "v1/chicago-votes.json", "ops/chicago/stats.json", "ops/chicago/hh-since.json",
                 "ops/chicago/to-confirm.json"):
        assert after[name] == before[name], name
    assert next(c for c in m2["cities"] if c["id"] == "chicago") == next(c for c in m1["cities"] if c["id"] == "chicago")
    # the same data again is built, and newer data is
    assert [(c["id"], c["count"]) for c in m2["cities"]] == [("nyc", 11), ("chicago", 10), ("seattle", 11)]
    assert (stats(site, "nyc")["osm_base"], stats(site, "chicago")["osm_base"], stats(site, "seattle")["osm_base"]) \
        == (NEW, BUILT, BUILT)
    assert any(line.startswith("== chicago: not built, kept as it was: the pull is of OpenStreetMap data of")
               for line in logged)


def test_a_pull_that_does_not_say_is_not_built_over_a_file_that_does(tmp_path, bare):
    site = tmp_path / "site"
    first_run(site)
    problems = {}
    run.make({"nyc": nyc(11), "chicago": chicago(11), "seattle": seattle(11)}, site, areas=[NYC, CHICAGO, SEATTLE],
             now=DAY2, problems=problems, log=lambda *_: None, bases={"nyc": NEW, "seattle": NEW})
    assert problems == {"chicago": "the pull does not say which OpenStreetMap data it is of, and its published file "
                                   f"was built from data of {BUILT}"}


def test_one_area_alone_with_an_older_pull_writes_nothing(tmp_path, bare):
    site = tmp_path / "site"
    run.make(nyc(10), site, now=DAY1, log=lambda *_: None, bases={"nyc": BUILT})
    before = snapshot(site)
    with pytest.raises(IOError, match=f"older than its published file's \\({BUILT}\\)"):
        run.make(nyc(12), site, now=DAY2, log=lambda *_: None, bases={"nyc": OLD})
    assert snapshot(site) == before


# ---------------------------------------------------------------- the command, as the Action runs it

@pytest.fixture
def cli(tmp_path, bare, monkeypatch):
    """run.main as a GitHub Actions step, on saved pulls or on a live pull whose servers answer by a rule."""
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out.txt"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    monkeypatch.setattr(A, "select", lambda names=None, folder=None: [NYC, CHICAGO, SEATTLE])

    def go(capsys, now, *args):
        for name in ("out.txt", "summary.md"):
            (tmp_path / name).write_text("")
        monkeypatch.setattr(run, "now_iso", lambda: now)
        code = run.main(["--site", str(tmp_path / "site"), "--area", "all", *args])
        io = capsys.readouterr()
        outputs = dict(line.split("=", 1) for line in (tmp_path / "out.txt").read_text().splitlines())
        return code, outputs, (tmp_path / "summary.md").read_text(), io
    return go


def save_pulls(folder, base, sizes=(10, 10, 10)):
    folder.mkdir(exist_ok=True)
    for area_id, make, n in zip(("nyc", "chicago", "seattle"), (nyc, chicago, seattle), sizes):
        (folder / f"{area_id}.json").write_text(json.dumps(doc(make(n), base)))


def test_the_night_of_the_30th_from_the_command(cli, capsys, tmp_path, monkeypatch):
    # the switch's run, from fresh data
    save_pulls(tmp_path / "first", BUILT)
    code, out, summary, io = cli(capsys, DAY1, "--osm-dir", str(tmp_path / "first"))
    assert code == 0 and f"| chicago | built | 10 | {BUILT} | |" in summary
    before = snapshot(tmp_path / "site")
    # the next run's only answers came from the mirror a day behind. Chicago's has more places here, so a build
    # from it would change Chicago's file (that night's 611 -> 618 came from the address step, not the pull)
    seen, data = {}, {}

    def pull(areas, *, floors=None, **kw):
        seen.update(floors)
        return {a.id: doc({"nyc": nyc, "chicago": chicago, "seattle": seattle}[a.id](17 if a.id == "chicago" else 10),
                          data.get(a.id, OLD)) for a in areas}, {}
    monkeypatch.setattr(osm, "pull", pull)
    code, out, summary, io = cli(capsys, DAY2, "--save-osm-dir", str(tmp_path / "pulls"))
    # the pull was told what each area was built from
    assert seen == {"nyc": BUILT, "chicago": BUILT, "seattle": BUILT}
    # no area could be built, so nothing was written and the job fails: the feed of 22:44Z stays up as it was
    why = f"the pull is of OpenStreetMap data of {OLD}, older than its published file's ({BUILT})"
    assert code == 1 and out == {} and snapshot(tmp_path / "site") == before
    assert summary.startswith(f"**Not published.** no area could be built: nyc: {why}; chicago: {why}")
    assert f"| chicago | {BUILT} | {why} |" in summary
    # New York answered by a server that is up to date, the others by the mirror: New York goes out, they are kept
    data["nyc"] = NEW
    code, out, summary, io = cli(capsys, DAY2, "--save-osm-dir", str(tmp_path / "pulls"))
    assert code == 0 and out == {"changed": "true", "not_built": "chicago seattle", "first_kept": "false"}
    assert f"| nyc | built | 10 | {NEW} | |" in summary
    assert f"| chicago | **kept as it was** | 10 | {BUILT} | {why} |" in summary
    assert f"::warning::chicago: kept as it was: {why}" in io.err and "::error::" not in io.err
    after = snapshot(tmp_path / "site")
    # New York's places are the same ten, so its places file keeps its bytes; its statistics say the new data
    assert [name for name in after if after[name] != before[name]] == \
        ["ops/stats.json", "ops/to-confirm.json", "v1/manifest.json"]
    assert stats(tmp_path / "site", "nyc")["osm_base"] == NEW and run.built_from(tmp_path / "site", "chicago") == BUILT


def test_the_second_build_from_the_saved_pulls_keeps_to_the_same_rule(cli, capsys, tmp_path):
    # refresh builds a second time, from the pulls it saved, when it found new street addresses
    save_pulls(tmp_path / "first", NEW)
    assert cli(capsys, DAY1, "--osm-dir", str(tmp_path / "first"))[0] == 0
    save_pulls(tmp_path / "again", NEW, sizes=(10, 11, 10))
    code, out, summary, io = cli(capsys, DAY2, "--osm-dir", str(tmp_path / "again"), "--chains", "off")
    assert code == 0 and f"| chicago | built | 11 | {NEW} | |" in summary
    # an older saved pull is held back too, whoever saved it
    before = snapshot(tmp_path / "site")
    save_pulls(tmp_path / "older", OLD, sizes=(12, 12, 12))
    code, out, summary, io = cli(capsys, DAY2, "--osm-dir", str(tmp_path / "older"))
    assert code == 1 and "older than its published file's" in summary and snapshot(tmp_path / "site") == before


def test_saved_pulls_say_what_data_they_are_of(tmp_path):
    (tmp_path / "nyc.json").write_text(json.dumps(doc(nyc(2), BUILT)))
    (tmp_path / "chicago.json").write_text(json.dumps({"elements": chicago(3)}))
    bases = {}
    pulls, failed = run.read_pulls([NYC, CHICAGO], osm_dir=tmp_path, bases=bases)
    assert failed == {} and bases == {"nyc": BUILT, "chicago": None}
    bases = {}
    run.read_pulls([NYC], osm_file=tmp_path / "nyc.json", bases=bases)
    assert bases == {"nyc": BUILT}
