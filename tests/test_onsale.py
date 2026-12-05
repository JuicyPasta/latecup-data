"""Quarantine rules that end at an instant, the rule that ends itself the
hour Latecup is on sale on the App Store, and the commit that writes that
end into quarantine.json on main. The App Store lookup is stubbed in every
test (tests/conftest.py blocks the real one); every repository is a
throwaway in the test's own folder. Install ids are made up."""
import json
import os
import subprocess
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from latecup_data import hours as H, onsale, votes

NY = ZoneInfo("America/New_York")
UTC = timezone.utc
SHIPPED = votes.ROOT / "quarantine.json"


def before_sale():
    """quarantine.json as it is until the job ends the App Review rule: the
    shipped file with `until` null again on every rule that ends on sale.
    The day the job commits the end, the shipped file changes; these tests
    (and `refresh`, which runs them before it publishes) must not care."""
    from latecup_data import onsale as O
    doc = json.loads(SHIPPED.read_text())
    for r in doc["rules"]:
        if r.get("ends_on_sale"):
            r["until"] = None
    return O.dump(doc)


def presale_rules(tmp_path):
    path = tmp_path / "quarantine-before-sale.json"
    path.write_text(before_sale())
    return votes.load_quarantine(path)
APP = "6839014629"
FOUND = {"resultCount": 1, "results": [{"kind": "software", "trackId": 6839014629, "trackName": "Latecup"}]}
NOT_FOUND = {"resultCount": 0, "results": []}
TABLE = H.parse("Mo-Su 08:00-23:00")
HH = H.table_hash(TABLE)
REAL_LOOKUP = onsale.lookup          # tests/conftest.py puts a stub in its place for every test


def iid(n):
    return f"{n:08x}-0000-4000-8000-{n:012x}"


def row(when, platform, kind="rate"):
    return (when, kind, "n1", {}, platform)


def write_rules(path, *rules):
    path.write_text(json.dumps({"rules": list(rules)}))
    return path


def ios(**more):
    return dict({"platform": "ios", "from": "2026-11-30", "until": None, "why": "App Review"}, **more)


# ---------------------------------------------------------------- `until` as an instant

def test_until_may_be_an_instant_and_drops_the_rows_strictly_before_it(tmp_path):
    rules = votes.load_quarantine(write_rules(tmp_path / "q.json", ios(until="2026-12-08T14:00:00Z")))
    end = datetime(2026, 12, 8, 14, 0, tzinfo=UTC)
    assert rules[0]["until"] == end
    assert votes.quarantined(row(end - timedelta(seconds=1), "ios"), rules, NY)          # App Review's last tap
    assert not votes.quarantined(row(end, "ios"), rules, NY)                             # the hour it is on sale
    assert not votes.quarantined(row(end + timedelta(days=30), "ios"), rules, NY)
    assert not votes.quarantined(row(end - timedelta(seconds=1), "android"), rules, NY)   # other platforms: not this rule
    # `from` is still a New York day: 23:59 on 11-29 there is before the rule
    assert not votes.quarantined(row(datetime(2026, 11, 30, 4, 59, tzinfo=UTC), "ios"), rules, NY)
    assert votes.quarantined(row(datetime(2026, 11, 30, 5, 0, tzinfo=UTC), "ios"), rules, NY)
    # any zone: the same instant
    same = votes.load_quarantine(write_rules(tmp_path / "q2.json", ios(until="2026-12-08T09:00:00-05:00")))
    assert same[0]["until"] == end


def test_a_plain_date_still_means_through_that_new_york_day(tmp_path):
    rules = votes.load_quarantine(write_rules(tmp_path / "q.json", ios(until="2026-12-07")))
    assert rules[0]["until"] == date(2026, 12, 7)
    assert votes.quarantined(row(datetime(2026, 12, 8, 4, 59, tzinfo=UTC), "ios"), rules, NY)      # 23:59 on 12-07
    assert not votes.quarantined(row(datetime(2026, 12, 8, 5, 0, tzinfo=UTC), "ios"), rules, NY)   # 00:00 on 12-08


@pytest.mark.parametrize("rule", [
    ios(until="2026-12-08T14:00:00"),                    # an instant with no zone
    ios(until="2026-11-30T04:00:00Z"),                   # before the rule's first New York day began
    ios(until="next week"),
    ios(until=20261208),
    ios(ends_on_sale=6839014629),                        # the id is a string
    ios(ends_on_sale="Latecup"),
    ios(ends_on_sale=""),
])
def test_a_rule_with_a_bad_end_stops_the_run(tmp_path, rule):
    with pytest.raises(ValueError, match="quarantine.json"):
        votes.load_quarantine(write_rules(tmp_path / "q.json", rule))


# ---------------------------------------------------------------- the shipped rules

def test_the_shipped_rules_drop_the_test_devices_rows_and_keep_android_quarantined():
    rules = votes.load_quarantine()
    # the New York test ratings: an iOS build-3 install at 01:44 ET on 2026-11-25 and a TestFlight device at
    # 05:15 ET on 2026-11-26, both before the App Review rule of 2026-11-30; and every iOS row from 2026-11-24 on
    for when in ("2026-11-24 00:00:00", "2026-11-25 01:44:00", "2026-11-26 05:15:00", "2026-11-29 23:59:59",
                 "2026-11-30 00:00:00", "2026-12-04 23:59:59"):      # (the rule can end no earlier than 2026-12-05)
        assert votes.quarantined(row(votes.parse_time(when, NY), "ios"), rules, NY), when
    assert not votes.quarantined(row(votes.parse_time("2026-11-23 23:59:59", NY), "ios"), rules, NY)
    # Android: the Play closed test, from 2026-11-24 and still running
    assert votes.quarantined(row(votes.parse_time("2027-01-05 09:00:00", NY), "android"), rules, NY)
    assert [r for r in rules if r["platform"] == "android"] == [
        {"platform": "android", "from": date(2026, 11, 24), "until": None,
         "why": "Google Play closed test with paid testers", "ends_on_sale": None}]
    # the App Review rule runs until the App Store has the app, and then ends at an instant (the job writes it)
    review = [r for r in rules if r["platform"] == "ios" and r["from"] == date(2026, 11, 30)]
    assert len(review) == 1 and review[0]["ends_on_sale"] == APP
    assert review[0]["until"] is None or (isinstance(review[0]["until"], datetime)
                                          and review[0]["until"] >= datetime(2026, 12, 5, 5, 0, tzinfo=UTC))
    assert "on sale" in review[0]["why"] and "until" in review[0]["why"]
    # the web is never held back
    assert not votes.quarantined(row(votes.parse_time("2026-11-25 01:44:00", NY), "web"), rules, NY)


def test_no_shipped_rule_was_deleted():
    # every rule the file had at 8b49ed1, by platform and first day, is still there
    rules = {(r["platform"], r["from"].isoformat()) for r in votes.load_quarantine()}
    assert {("android", "2026-11-24"), ("ios", "2026-11-30")} <= rules
    assert ("ios", "2026-11-24") in rules


def test_the_four_new_york_test_ratings_leave_the_votes_file(tmp_path):
    site = tmp_path / "site"
    (site / "v1").mkdir(parents=True)
    (site / "ops").mkdir()
    ids = ("n9015071213", "n1999231230", "n14111515436", "n6345862104")
    places = [{"id": pid, "name": pid, "addr": "1 A St", "hours": TABLE, "hh": HH, "src": "osm", "checked": None}
              for pid in ids]
    (site / "v1" / "nyc.json").write_text(json.dumps({"places": places}))
    rows = ["timestamp,type,place_id,note,platform",
            f"2026-11-25 01:44:00,rate,n9015071213,v=1;iid={iid(1)};stars=1,ios",
            f"2026-11-25 01:44:30,attest,n9015071213,v=1;iid={iid(1)};hh={HH},ios",
            f"2026-11-26 05:15:00,rate,n1999231230,v=1;iid={iid(2)};stars=3,ios",
            f"2026-11-26 05:15:20,rate,n14111515436,v=1;iid={iid(2)};stars=2,ios",
            f"2026-11-26 05:15:40,rate,n6345862104,v=1;iid={iid(2)};stars=5,ios",
            f"2026-11-27 18:00:00,rate,n6345862104,v=1;iid={iid(3)};stars=4,web"]

    def published(rules):
        votes.make(site, "\n".join(rows), now="2026-12-05T15:37:00Z", log=lambda *_: None, rules=rules)
        return json.loads((site / "v1" / "nyc-votes.json").read_text())["votes"]

    # the rules as they were: the test devices' ratings show on four real cafés
    before = votes.load_quarantine(write_rules(tmp_path / "before.json",
                                               {"platform": "android", "from": "2026-11-24", "until": None, "why": "x"},
                                               ios(why="App Review of 1.1.0 (4)")))
    assert set(published(before)) == set(ids)
    # the shipped rules: only the web visitor's rating is left
    assert published(votes.load_quarantine()) == {"n6345862104": {"stars": [4.0, 1]}}


# ---------------------------------------------------------------- the lookup

def test_the_first_run_that_finds_the_app_on_sale_ends_the_rule_at_the_start_of_its_hour(tmp_path):
    rules = presale_rules(tmp_path)
    asked, lines = [], []

    def fetch(app_id):
        asked.append(app_id)
        return FOUND
    plan = onsale.check(rules, "2026-12-08T14:37:12Z", fetch=fetch, log=lines.append)
    assert asked == [APP]                                                 # one lookup, for the one rule that asks
    assert plan == [{"platform": "ios", "from": "2026-11-30", "ends_on_sale": APP, "until": "2026-12-08T14:00:00Z"}]
    review = next(r for r in rules if r.get("ends_on_sale"))
    assert review["until"] == datetime(2026, 12, 8, 14, 0, tzinfo=UTC)
    assert all(r["until"] is None for r in rules if r["platform"] == "android")
    assert any("on sale" in line for line in lines)
    # a reviewer's tap of 13:59 stays out; a user's of 14:01 counts
    assert votes.quarantined(row(datetime(2026, 12, 8, 13, 59, tzinfo=UTC), "ios"), rules, NY)
    assert not votes.quarantined(row(datetime(2026, 12, 8, 14, 1, tzinfo=UTC), "ios"), rules, NY)


def _raises(error):
    def fetch(app_id):
        raise error
    return fetch


@pytest.mark.parametrize("fetch", [
    lambda app_id: NOT_FOUND,
    lambda app_id: {"resultCount": 1, "results": [{"trackId": 284882215}]},     # some other app
    lambda app_id: {"results": "nope"},
    lambda app_id: ["not", "a", "dict"],
    lambda app_id: None,
    _raises(IOError("GET failed")),
    _raises(TimeoutError("timed out")),
    _raises(ValueError("not JSON")),
])
def test_a_lookup_that_fails_or_finds_nothing_keeps_the_rule_running(fetch, tmp_path):
    rules = presale_rules(tmp_path)
    lines = []
    assert onsale.check(rules, "2026-12-08T14:37:12Z", fetch=fetch, log=lines.append) == []
    assert all(r["until"] is None for r in rules if r["platform"] == "ios" and r["from"] == date(2026, 11, 30))
    assert votes.quarantined(row(datetime(2026, 12, 8, 14, 1, tzinfo=UTC), "ios"), rules, NY)
    assert lines and "keeps running" in lines[-1]


def test_a_rule_that_has_ended_or_does_not_ask_is_never_looked_up(tmp_path):
    rules = votes.load_quarantine(write_rules(tmp_path / "q.json",
                                              ios(until="2026-12-08T14:00:00Z", ends_on_sale=APP),
                                              {"platform": "android", "from": "2026-11-24", "until": None, "why": "x"}))
    asked = []
    assert onsale.check(rules, "2026-12-09T14:37:12Z", fetch=lambda app_id: asked.append(app_id) or FOUND) == []
    assert asked == [] and rules[0]["until"] == datetime(2026, 12, 8, 14, 0, tzinfo=UTC)


def test_the_real_lookup_reads_the_public_endpoint(monkeypatch):
    # the URL and the parsing, with the network call itself stubbed
    asked = []
    monkeypatch.setattr(onsale.http, "get", lambda url, **kw: asked.append(url) or json.dumps(FOUND).encode())
    assert REAL_LOOKUP(APP) == FOUND
    assert asked == [f"https://itunes.apple.com/lookup?id={APP}&country=us"]


# ---------------------------------------------------------------- the hourly job, end to end

def nyc_site(tmp_path):
    site = tmp_path / "site"
    (site / "v1").mkdir(parents=True)
    (site / "ops").mkdir()
    places = [{"id": "n1", "name": "A", "addr": "1 A St", "hours": TABLE, "hh": HH, "src": "osm", "checked": None}]
    (site / "v1" / "nyc.json").write_text(json.dumps({"places": places}))
    return site


ROWS = "\n".join(["timestamp,type,place_id,note,platform",
                  f"2026-12-08 08:59:00,rate,n1,v=1;iid={iid(1)};stars=1,ios",         # 13:59 UTC: App Review
                  f"2026-12-08 09:05:00,rate,n1,v=1;iid={iid(2)};stars=5,ios",         # 14:05 UTC: the first user
                  f"2026-12-08 09:10:00,rate,n1,v=1;iid={iid(3)};stars=2,android",     # the Play closed test
                  f"2026-12-08 09:15:00,attest,n1,v=1;iid={iid(4)};hh={HH},web"])


def hourly(tmp_path, monkeypatch, fetch, now="2026-12-08T14:37:12Z"):
    out, plan = tmp_path / "github-output", tmp_path / "quarantine-plan.json"
    for p in (out, plan):
        if p.exists():
            p.unlink()
    monkeypatch.setenv("REPORTS_CSV_URL", "https://docs.example/secret-address/pub?output=csv")
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setattr(votes.http, "get", lambda url, **_: ROWS.encode())
    monkeypatch.setattr(onsale, "lookup", fetch)
    monkeypatch.setattr(votes, "now_iso", lambda: now)
    presale, load = tmp_path / "quarantine-before-sale.json", votes.load_quarantine
    presale.write_text(before_sale())
    monkeypatch.setattr(votes, "load_quarantine", lambda path=None: load(presale))
    site = tmp_path / "site"
    assert votes.main(["--site", str(site), "--quarantine-plan", str(plan)]) == 0
    outputs = dict(line.split("=", 1) for line in out.read_text().splitlines())
    return outputs, json.loads(plan.read_text()) if plan.exists() else None, \
        json.loads((site / "v1" / "nyc-votes.json").read_text())["votes"]


def test_the_run_that_sees_it_on_sale_counts_with_the_new_end_and_plans_the_commit(tmp_path, monkeypatch, capsys):
    nyc_site(tmp_path)
    shipped = SHIPPED.read_text()
    # not on sale yet: the iPhone rows stay out, nothing to commit
    outputs, plan, published = hourly(tmp_path, monkeypatch, lambda app_id: NOT_FOUND)
    assert outputs["quarantine"] == "false" and plan is None
    assert published == {"n1": {"ok": [1, "2026-12-08"]}}
    # on sale: the reviewer's row of 13:59 UTC stays out, the user's of 14:05 counts, Android stays out
    outputs, plan, published = hourly(tmp_path, monkeypatch, lambda app_id: FOUND)
    assert outputs["quarantine"] == "true"
    assert plan == [{"platform": "ios", "from": "2026-11-30", "ends_on_sale": APP, "until": "2026-12-08T14:00:00Z"}]
    assert published == {"n1": {"ok": [1, "2026-12-08"], "stars": [5.0, 1]}}
    # the checkout's own file is not touched: the commit is made on main by its own step
    assert SHIPPED.read_text() == shipped
    said = capsys.readouterr()
    assert "secret-address" not in said.out + said.err and "0000-4000" not in said.out + said.err


# ---------------------------------------------------------------- the commit on main

def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.name=Hours Desk", "-c", "user.email=desk@example.com", *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A bare `origin` whose main has the shipped quarantine.json, the hourly
    job's checkout of it, and the hours desk's."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    origin, job, desk = tmp_path / "origin.git", tmp_path / "job", tmp_path / "desk"
    subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(origin)], check=True)
    subprocess.run(["git", "clone", "--quiet", str(origin), str(desk)], check=True, capture_output=True)
    git(desk, "checkout", "--quiet", "-b", "main")
    (desk / "quarantine.json").write_text(before_sale())
    (desk / "overrides").mkdir()
    (desk / "overrides" / "n1.json").write_text('{"id": "n1"}\n')
    git(desk, "add", ".")
    git(desk, "commit", "--quiet", "-m", "Hours desk: the first reading")
    git(desk, "push", "--quiet", "origin", "main")
    subprocess.run(["git", "clone", "--quiet", str(origin), str(job)], check=True, capture_output=True)
    return origin, job, desk


PLAN = [{"platform": "ios", "from": "2026-11-30", "ends_on_sale": APP, "until": "2026-12-08T14:00:00Z"}]


def desk_push(desk, name, text="x"):
    git(desk, "pull", "--quiet", "--rebase", "origin", "main")
    (desk / "overrides" / name).write_text(text)
    git(desk, "add", "overrides")
    git(desk, "commit", "--quiet", "-m", f"Hours desk: {name}")
    git(desk, "push", "--quiet", "origin", "main")


def test_the_end_is_one_commit_on_main_touching_quarantine_json_alone(world, tmp_path):
    origin, job, desk = world
    head = git(job, "rev-parse", "HEAD").strip()
    desk_push(desk, "n2.json")                                   # the desk pushed after the job's checkout
    assert onsale.end_on_main(job, PLAN) == 1
    main = git(origin, "rev-parse", "main").strip()
    assert git(origin, "log", "--format=%s", "main").splitlines()[:2] == [
        "Quarantine: Latecup is on sale; the iOS rule from 2026-11-30 ends at 2026-12-08T14:00:00Z",
        "Hours desk: n2.json"]
    assert git(origin, "diff", "--name-only", "main~1", "main").split() == ["quarantine.json"]
    assert git(origin, "log", "-1", "--format=%an <%ae>", "main").strip() == \
        "latecup-data pipeline <actions@users.noreply.github.com>"
    text = git(origin, "show", "main:quarantine.json")
    # one line changed: the rule's until, and nothing else in the file
    old, new = before_sale().splitlines(), text.splitlines()
    assert len(old) == len(new) and sum(a != b for a, b in zip(old, new)) == 1
    target = tmp_path / "after.json"
    target.write_text(text)
    rules = votes.load_quarantine(target)
    review = next(r for r in rules if r.get("ends_on_sale"))
    assert review["until"] == datetime(2026, 12, 8, 14, 0, tzinfo=UTC)
    assert len(rules) == len(votes.load_quarantine())
    # the job's own checkout is as it was: no commit on its HEAD, no file changed
    assert git(job, "rev-parse", "HEAD").strip() == head and git(job, "status", "--porcelain") == ""
    # run again (the next hour, before the checkout has it): main already says so, nothing is committed
    assert onsale.end_on_main(job, PLAN) == 0
    assert git(origin, "rev-parse", "main").strip() == main


def test_an_end_the_desk_already_wrote_stands(world):
    origin, job, desk = world
    git(desk, "pull", "--quiet", "--rebase", "origin", "main")
    q = json.loads((desk / "quarantine.json").read_text())
    for r in q["rules"]:
        if r.get("ends_on_sale"):
            r["until"] = "2026-12-08"
    (desk / "quarantine.json").write_text(json.dumps(q))
    git(desk, "commit", "--quiet", "-am", "Hours desk: the iOS rule ends")
    git(desk, "push", "--quiet", "origin", "main")
    main = git(origin, "rev-parse", "main").strip()
    assert onsale.end_on_main(job, PLAN) == 0
    assert git(origin, "rev-parse", "main").strip() == main


def test_a_push_that_loses_the_race_is_built_again_on_top(world, monkeypatch):
    origin, job, desk = world
    real = onsale._git
    raced = []

    def git_(repo, *args, **kw):
        if args[:1] == ("push",) and not raced:
            raced.append(1)
            desk_push(desk, "n3.json")                           # the desk was faster, between our fetch and push
        return real(repo, *args, **kw)
    monkeypatch.setattr(onsale, "_git", git_)
    assert onsale.end_on_main(job, PLAN, sleep=lambda s: None) == 2
    assert git(origin, "log", "--format=%s", "main").splitlines()[1] == "Hours desk: n3.json"
    assert git(origin, "diff", "--name-only", "main~1", "main").split() == ["quarantine.json"]


def test_every_attempt_lost_is_an_error(world, monkeypatch):
    _origin, job, _desk = world
    real = onsale._git

    def git_(repo, *args, **kw):
        if args[:1] == ("push",):
            return subprocess.CompletedProcess(args, 1, "", "rejected")
        return real(repo, *args, **kw)
    monkeypatch.setattr(onsale, "_git", git_)
    with pytest.raises(onsale.PushFailed):
        onsale.end_on_main(job, PLAN, tries=3, sleep=lambda s: None)


def test_it_refuses_a_commit_that_touches_anything_else(world, monkeypatch):
    origin, job, _desk = world
    main = git(origin, "rev-parse", "main").strip()
    real = onsale._tree

    def tree(repo, base, blob, path=onsale.PATH):
        listing = onsale._must(repo, "ls-tree", base)
        extra = onsale._must(repo, "hash-object", "-w", "--stdin", input="sneaky\n").strip()
        return onsale._must(repo, "mktree", input=listing + f"100644 blob {extra}\tsneaky.txt\n").strip() \
            if blob else real(repo, base, blob, path)
    monkeypatch.setattr(onsale, "_tree", tree)
    with pytest.raises(RuntimeError, match="refusing to push"):
        onsale.end_on_main(job, PLAN)
    assert git(origin, "rev-parse", "main").strip() == main


def test_the_step_reads_the_plan_the_count_wrote(world, tmp_path, capsys):
    origin, job, _desk = world
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(PLAN))
    assert onsale.main([str(plan), "--repo", str(job)]) == 0
    assert "pushed" in capsys.readouterr().out
    assert git(origin, "log", "-1", "--format=%s", "main").startswith("Quarantine: Latecup is on sale")
    plan.write_text("[]")
    assert onsale.main([str(plan), "--repo", str(job)]) == 0


def test_the_file_keeps_its_layout():
    # the commit rewrites quarantine.json in one layout, a rule a line, so its diff is the one line that changed.
    # Held on the layout dump writes, not on the repository's file: refresh runs these tests before it publishes,
    # and a hand edit in another layout must not hold the feed.
    doc = json.loads(SHIPPED.read_text())
    text = onsale.dump(doc)
    assert onsale.dump(json.loads(text)) == text
    assert json.loads(text) == doc
    lines = text.splitlines()
    for r in doc["rules"]:
        own = "    " + json.dumps(r, ensure_ascii=False)
        assert own in lines or own + "," in lines, r["why"]
