"""tools/compare_builds.py builds one area from one pull, whatever the repository says is live.

It stopped working when every area went live (2026-11-30): it built New York with `run.make(elements)` and
`run.main(--osm)` without naming the area, and with 32 live areas one pull is no longer one area's. These tests run
its build as it runs it, in a fresh interpreter on this checkout's own areas/ and switches.json, from a few cafés.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("compare_builds", ROOT / "tools" / "compare_builds.py")
cb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cb)

BUILT, OLD = "2026-11-30T22:38:35Z", "2026-11-29T21:21:19Z"


def save_pull(path, lat, lon, base=BUILT, n=4):
    els = [{"type": "node", "id": 9_000_000_000 + i, "lat": lat + i * 0.0003, "lon": lon,
            "tags": {"amenity": "cafe", "name": f"Test Cafe {i}", "addr:housenumber": str(10 + i),
                     "addr:street": "Main Street", "opening_hours": "Mo-Su 08:00-23:00"}} for i in range(n)]
    path.write_text(json.dumps({"osm3s": {"timestamp_osm_base": base}, "elements": els}))
    return path


def chain_cache(tmp_path):
    """A chain layer cache with one run and no chain's file in it: the layer opens, and has no store."""
    (tmp_path / "atp" / "2026-11-21-13-32-33").mkdir(parents=True)
    return tmp_path / "atp"


def build(tmp_path, area, pull, site="-"):
    out = tmp_path / f"out-{area}"
    out.mkdir()
    cache = tmp_path / "atp" if (tmp_path / "atp").exists() else chain_cache(tmp_path)
    done = subprocess.run([sys.executable, "-I", "-c", cb.BUILD, str(ROOT), str(out), area, str(pull), str(pull),
                           str(site), str(cache)], capture_output=True, text=True, cwd=tmp_path)
    assert done.returncode == 0, done.stderr[-3000:]
    return out, done.stdout


def test_its_build_makes_new_york_from_one_pull_with_every_area_live(tmp_path):
    out, printed = build(tmp_path, "nyc", save_pull(tmp_path / "nyc.json", 40.7301, -74.0027))
    assert sorted(p.name for p in out.iterdir()) == ["command", "fresh", "next-day"]
    for step in ("fresh", "command", "next-day"):
        m = json.loads((out / step / "v1" / "manifest.json").read_text())
        assert [c["id"] for c in m["cities"]] == ["nyc"] and (out / step / "v1" / "nyc.json").is_file()
        assert f"{step}: nyc: " in printed
    # a day later from the same pull, the places file keeps its bytes and so its hash
    assert (out / "command" / "v1" / "nyc.json").read_bytes() == (out / "next-day" / "v1" / "nyc.json").read_bytes()


def test_another_area_is_built_beside_new_york_on_a_copy_of_a_site(tmp_path):
    nyc, _ = build(tmp_path, "nyc", save_pull(tmp_path / "nyc.json", 40.7301, -74.0027))
    out, printed = build(tmp_path, "chicago", save_pull(tmp_path / "chicago.json", 41.8781, -87.6298),
                         site=nyc / "command")
    assert sorted(p.name for p in out.iterdir()) == ["next-day", "published"]
    for step in ("published", "next-day"):
        m = json.loads((out / step / "v1" / "manifest.json").read_text())
        assert [c["id"] for c in m["cities"]] == ["nyc", "chicago"] and f"{step}: chicago: " in printed
        # New York was not built again: its file is the site's
        assert (out / step / "v1" / "nyc.json").read_bytes() == (nyc / "command" / "v1" / "nyc.json").read_bytes()
    assert (out / "published" / "v1" / "chicago.json").read_bytes() == \
        (out / "next-day" / "v1" / "chicago.json").read_bytes()
    with pytest.raises(SystemExit, match="--area chicago needs --site"):
        cb.main(["HEAD", "--area", "chicago", "--osm", str(tmp_path / "chicago.json")])


def test_what_differs_names_the_keys(tmp_path):
    (tmp_path / "a.json").write_text('{"generated":"x","stats":{"n":1}}')
    (tmp_path / "b.json").write_text('{"generated":"x","osm_base":"y","stats":{"n":2}}')
    assert cb.what_differs(tmp_path / "a.json", tmp_path / "b.json", "main") == "only here: osm_base; changed: stats"
    (tmp_path / "c.json").write_text('{"stats":{"n":1},"generated":"x"}')
    assert cb.what_differs(tmp_path / "a.json", tmp_path / "c.json", "main") == \
        "the same keys and values, written another way"
    (tmp_path / "d.txt").write_text("not json")
    assert cb.what_differs(tmp_path / "a.json", tmp_path / "d.txt", "main") == ""


def test_pulls_the_pipeline_would_not_build_from_are_refused_before_anything_is_built(tmp_path):
    site = tmp_path / "site"
    (site / "ops" / "chicago").mkdir(parents=True)
    (site / "ops" / "chicago" / "stats.json").write_text(json.dumps({"generated": "z", "osm_base": BUILT}))
    old = save_pull(tmp_path / "old.json", 41.8781, -87.6298, base=OLD)
    new = save_pull(tmp_path / "new.json", 41.8781, -87.6298, base=BUILT)
    with pytest.raises(SystemExit, match=f"its chicago was built from data of {BUILT}, newer than the pull's"):
        cb.main(["HEAD", "--area", "chicago", "--osm", str(old), "--site", str(site)])
    with pytest.raises(SystemExit, match="--next is of data of 2026-11-29T21:21:19Z, older than --osm's"):
        cb.main(["HEAD", "--area", "nyc", "--osm", str(new), "--next", str(old)])
    with pytest.raises(SystemExit, match="no such area"):
        cb.main(["HEAD", "--area", "atlantis"])
    assert cb.built_from(site, "chicago") == BUILT and cb.built_from(site, "nyc") is None
