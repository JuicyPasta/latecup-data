"""Build one area from one saved pull, with another commit's code and with this checkout's, and compare every file.

usage: python tools/compare_builds.py <git ref> [--area nyc] [--osm work/osm.json] [--next other-pull.json]
                                      [--site folder] [--chains-cache work/atp]

The proof that a change to the pipeline leaves the published feed alone:
both builds are given the same pull and the same clock, so the places file,
the manifest and the working files must come out byte for byte the same.
Each side does what the daily job does, in a folder of its own:

  fresh      a first build of the area into an empty folder, by run.make;
  command    the same by the command the workflow runs (python -m
             latecup_data.run --site ... --area ID --osm ...), which is
             where the switches are read;
  next-day   the command again on top of that, a day later, from the pull
             given with --next (default: the same pull, so the places are
             unchanged and the file must keep its hash);
  published  with --site: the command on a copy of a site that is already
             published (a clone of gh-pages), as the Action runs it. The
             site's other areas stay as they are, and the manifest is
             checked with all of them.

--area is the area to build (default: nyc), and --osm is that area's pull
(`python -m latecup_data.osm work/chicago.json chicago` saves one). Every
area is live since 2026-11-30, so a run that names no area builds all 32,
and one pull is one area's: the command names it. An area other than New
York needs --site: a manifest without New York is refused (the app that is
out reads cities[0]), so there is no fresh or command step for it, and its
next-day step is built on top of the published one.

With `chain_layer` on (switches.json), the command reads the chain layer's
downloads from --chains-cache (default: work/atp) and does not go to the
network, so both sides read the same files.

The pipeline does not build an area from older OpenStreetMap data than its
published file was built from (`osm_base` in its run statistics), so --next
must not be older than --osm, nor --osm older than what the --site copy was
built from.

The other commit's code is exported with `git archive` into a temporary
folder; nothing in the repository is touched and nothing is asked of the
network. Exits 1 when a file differs; for a JSON file that differs it says
which keys do.
"""
import filecmp
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRST = "nyc"                       # New York's working files are in ops/, another area's in ops/<id>/
BUILD = """
import contextlib, io, json, shutil, sys
from pathlib import Path
root, out, area_id, pull, later, start, cache = sys.argv[1:8]
sys.path.insert(0, root)
import latecup_data
from latecup_data import areas, run
assert latecup_data.__file__.startswith(root), latecup_data.__file__
out = Path(out)

def command(site, osm, now):
    run.now_iso = lambda: now
    with contextlib.redirect_stdout(io.StringIO()):
        code = run.main(["--site", str(site), "--area", area_id, "--osm", osm,
                         "--chains-offline", "--chains-cache", cache])
    assert code == 0, f"the command ended with {code}"

if area_id == areas.FIRST:
    run.make(json.load(open(pull))["elements"], out / "fresh", areas=[areas.get(area_id)],
             now="2026-01-01T00:00:00Z", log=lambda *_: None)
    command(out / "command", pull, "2026-01-01T00:00:00Z")
    shutil.copytree(out / "command", out / "next-day")
    command(out / "next-day", later, "2026-01-02T00:00:00Z")
if start != "-":
    shutil.copytree(start, out / "published", ignore=shutil.ignore_patterns(".git"))
    command(out / "published", pull, "2026-01-03T00:00:00Z")
    if area_id != areas.FIRST:
        shutil.copytree(out / "published", out / "next-day")
        command(out / "next-day", later, "2026-01-04T00:00:00Z")
for step in sorted(p.name for p in out.iterdir()):
    m = json.loads((out / step / "v1" / "manifest.json").read_text())
    print(step + ": " + "; ".join(f"{c['id']}: {c['count']} places, {c['confirmed']} confirmed, {c['bytes']} bytes, "
                                  f"sha256 {c['sha256'][:12]}, updated {c['updated']}"
                                  for c in m["cities"] if c["id"] == area_id)
          + f" ({len(m['cities'])} area(s) in the manifest)")
"""


def _when(stamp):
    try:
        return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def data_of(pull):
    """The OpenStreetMap data a saved pull is of (Overpass's timestamp_osm_base), or None."""
    try:
        base = json.loads(Path(pull).read_text()).get("osm3s", {}).get("timestamp_osm_base")
    except (OSError, ValueError, AttributeError):
        return None
    return base if _when(base) else None


def built_from(site, area):
    """The data a site's file of the area was built from (`osm_base` in its run statistics), or None."""
    stats = Path(site) / "ops" / ("" if area == FIRST else area) / "stats.json"
    try:
        base = json.loads(stats.read_text()).get("osm_base")
    except (OSError, ValueError, AttributeError):
        return None
    return base if _when(base) else None


def older(base, floor):
    """As osm.older: data of `base` is older than `floor`; data that does not say cannot show it is not."""
    return _when(floor) is not None and (_when(base) is None or _when(base) < _when(floor))


def what_differs(a, b, ref):
    """For two files that differ: which top-level keys, when both are JSON objects."""
    try:
        x, y = json.loads(Path(a).read_bytes()), json.loads(Path(b).read_bytes())
    except (OSError, ValueError):
        return ""
    if not (isinstance(x, dict) and isinstance(y, dict)):
        return ""
    parts = [f"{label}: {', '.join(keys)}" for label, keys in (
        ("only here", [k for k in y if k not in x]),
        (f"only in {ref}", [k for k in x if k not in y]),
        ("changed", [k for k in x if k in y and x[k] != y[k]])) if keys]
    return "; ".join(parts) or "the same keys and values, written another way"


def main(argv):
    if not argv or argv[0].startswith("-"):
        raise SystemExit(__doc__)
    ref = argv[0]

    def opt(name, default):
        return Path(argv[argv.index(name) + 1]).resolve() if name in argv else default
    area = argv[argv.index("--area") + 1] if "--area" in argv else FIRST
    if not (ROOT / "areas" / f"{area}.json").is_file():
        raise SystemExit(f"--area: no such area: {area!r} (areas/{area}.json)")
    if area != FIRST and "--site" not in argv:
        raise SystemExit(f"--area {area} needs --site, a copy of a published site: a manifest without New York is "
                         "refused (the app that is out reads cities[0]), so another area is built beside it")
    pull = opt("--osm", (ROOT / "work" / "osm.json").resolve())
    later = opt("--next", pull)
    start = opt("--site", None)
    cache = opt("--chains-cache", (ROOT / "work" / "atp").resolve())
    base = data_of(pull)
    print(f"{area} from {pull} (OpenStreetMap data of {base or 'an unknown date'})")
    if older(data_of(later), base):
        raise SystemExit(f"--next is of data of {data_of(later) or 'an unknown date'}, older than --osm's ({base}): "
                         "the pipeline would keep the area as it was. Give a newer pull, or none")
    if start and older(base, built_from(start, area)):
        raise SystemExit(f"--site: its {area} was built from data of {built_from(start, area)}, newer than the pull's "
                         f"({base or 'an unknown date'}): the pipeline would keep the area as it was. Take a fresh "
                         f"pull: python -m latecup_data.osm work/{area}.json {area}")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        other = tmp / "other"
        other.mkdir()
        archive = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", ref], check=True,
                                 capture_output=True).stdout
        (tmp / "other.tar").write_bytes(archive)
        with tarfile.open(tmp / "other.tar") as tar:
            tar.extractall(other, filter="data")
        sites = {}
        for name, root in ((ref, other), ("this checkout", ROOT)):
            out = tmp / ("sites-" + ("other" if root is other else "here"))
            out.mkdir()
            done = subprocess.run([sys.executable, "-I", "-c", BUILD, str(root), str(out), area, str(pull), str(later),
                                   str(start or "-"), str(cache)], capture_output=True, text=True, cwd=tmp)
            if done.returncode:
                print(done.stderr[-3000:], file=sys.stderr)
                raise SystemExit(f"{name}: the build failed")
            print(f"{name}:\n  " + done.stdout.strip().replace("\n", "\n  "))
            sites[name] = out
        a, b = sites.values()
        files = sorted({str(p.relative_to(a)) for p in a.rglob("*") if p.is_file()} |
                       {str(p.relative_to(b)) for p in b.rglob("*") if p.is_file()})
        same = True
        for f in files:
            ok = (a / f).is_file() and (b / f).is_file() and filecmp.cmp(a / f, b / f, shallow=False)
            same &= ok
            digest = hashlib.sha256((b / f).read_bytes()).hexdigest()[:12] if (b / f).is_file() else "missing"
            why = "" if ok or not ((a / f).is_file() and (b / f).is_file()) else what_differs(a / f, b / f, ref)
            print(f"  {'same     ' if ok else 'DIFFERENT'} {f}  ({digest})" + (f"  {why}" if why else ""))
        print(f"{len(files)} files: " + ("byte-identical" if same else "NOT identical"))
        return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
