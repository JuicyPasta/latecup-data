"""A quarantine rule that ends by itself the hour the app is on sale.

usage: python -m latecup_data.onsale <plan.json> [--repo .] [--remote origin] [--branch main]

A rule in quarantine.json may carry `"ends_on_sale": "<App Store id>"`. While
its `until` is null, the hourly votes step asks the App Store's public lookup
for that id (check()). The first run that finds the app sets `until` to the
start of its own UTC hour: App Review's taps come before the approval and the
lookup lags the release by about an hour, so everything before that hour
stays out and every iPhone row from it on counts. That run counts with the
new `until` at once, and writes it to a plan file
(`votes --quarantine-plan`).

This module's command then writes that `until` into quarantine.json on the
branch (end_on_main()): one commit that touches quarantine.json and nothing
else, built on whatever the branch has when it is made (fetch, the file as
the branch has it, commit, push, and again when someone was faster). Nothing
is forced, the job's own checkout is not touched, and an end somebody wrote
by hand in the meantime stands. If the commit never lands, the next run
finds the app again and plans its own hour.

A lookup that fails, times out or finds nothing keeps the rule running: the
safe side.
"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import http
from .ledger import WHO, PushFailed

PATH = "quarantine.json"
LOOKUP = "https://itunes.apple.com/lookup?id={id}&country=us"
_NAMES = {"ios": "iOS", "android": "Android", "web": "web"}


def lookup(app_id):
    """The App Store's public lookup for one app, US store -> its JSON.
    Raises on a network error, a timeout or an answer that is not JSON."""
    return json.loads(http.get(LOOKUP.format(id=app_id), retries=2, backoff=5, timeout=20))


def found(answer, app_id):
    """True when the lookup's answer lists the app: it is on sale."""
    results = answer.get("results") if isinstance(answer, dict) else None
    return isinstance(results, list) and any(isinstance(r, dict) and str(r.get("trackId")) == app_id for r in results)


def _stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def check(rules, now, fetch=None, log=print):
    """Ask the App Store about every rule that ends on sale and has not
    ended. A rule whose app is found gets `until` = the start of the UTC
    hour of `now` (the run's time, "YYYY-MM-DDTHH:MM:SSZ"), in `rules`
    itself, so this run already counts with it.

    fetch: app id -> the lookup's JSON (default lookup()).
    -> the plan: [{"platform", "from", "ends_on_sale", "until"}], one per rule ended."""
    fetch = fetch or lookup
    hour = datetime.strptime(now, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc, minute=0, second=0)
    plan, answers = [], {}
    for r in rules:
        app_id = r.get("ends_on_sale")
        if not app_id or r["until"] is not None:
            continue
        name = f"the {r['platform']} rule from {r['from'].isoformat()}"
        if app_id not in answers:
            try:
                answers[app_id] = found(fetch(app_id), app_id)
            except Exception as e:      # noqa: BLE001 (whatever went wrong, the rule keeps running)
                answers[app_id] = e
        got = answers[app_id]
        if got is True:
            r["until"] = hour
            plan.append({"platform": r["platform"], "from": r["from"].isoformat(), "ends_on_sale": app_id,
                         "until": _stamp(hour)})
            log(f"App Store app {app_id} is on sale: {name} ends at {_stamp(hour)}; its rows from then on count")
        elif got is False:
            log(f"App Store app {app_id} is not on sale yet: {name} keeps running")
        else:
            log(f"::warning::the App Store lookup for app {app_id} failed ({type(got).__name__}): {name} keeps running")
    return plan


def dump(doc):
    """quarantine.json in its own layout: a key a line, a rule a line, so a
    commit that ends a rule is a one-line diff."""
    parts = [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in doc.items() if k != "rules"]
    rules = ",\n".join(f"    {json.dumps(r, ensure_ascii=False)}" for r in doc["rules"])
    parts.append(f'  "rules": [\n{rules}\n  ]')
    return "{\n" + ",\n".join(parts) + "\n}\n"


def apply(text, plan):
    """quarantine.json as the branch has it, with each planned end written
    into its rule (same platform, first day and app id, `until` still null).
    -> the new text, or None when there is nothing left to end (somebody
    ended the rule already). Raises ValueError when the result would not be
    a valid quarantine file."""
    from .votes import parse_quarantine
    doc = json.loads(text)
    hit = False
    for want in plan:
        for r in doc.get("rules", []) if isinstance(doc, dict) else []:
            if isinstance(r, dict) and r.get("until") is None and \
                    all(r.get(k) == want[k] for k in ("platform", "from", "ends_on_sale")):
                r["until"] = want["until"]
                hit = True
    if not hit:
        return None
    new = dump(doc)
    parse_quarantine(json.loads(new))
    return new


def message(plan):
    first = "; ".join(f"the {_NAMES.get(w['platform'], w['platform'])} rule from {w['from']} ends at {w['until']}"
                      for w in plan)
    apps = ", ".join(sorted({w["ends_on_sale"] for w in plan}))
    return (f"Quarantine: Latecup is on sale; {first}\n\n"
            f"The hourly votes job found App Store app {apps} in the public lookup "
            f"({LOOKUP.format(id=apps)}). Rows from before that instant stay out (App Review's, "
            f"TestFlight's, our release checks'); rows from it on count.")


def _git(repo, *args, who=False, input=None):
    cmd = ["git", "-C", str(repo)]
    if who:
        cmd += ["-c", f"user.name={WHO[0]}", "-c", f"user.email={WHO[1]}"]
    return subprocess.run(cmd + list(args), capture_output=True, text=True, input=input)


def _must(repo, *args, **kw):
    r = _git(repo, *args, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def _tree(repo, base, blob, path=PATH):
    """The tree of commit `base` with the top-level file `path` replaced by `blob`."""
    entries = [e for e in _must(repo, "ls-tree", "-z", base).split("\0") if e]
    out = [f"100644 blob {blob}\t{path}" if e.split("\t", 1)[1] == path else e for e in entries]
    if out == entries:
        out.append(f"100644 blob {blob}\t{path}")
    return _must(repo, "mktree", "-z", input="\0".join(out) + "\0").strip()


def end_on_main(repo, plan, remote="origin", branch="main", tries=5, wait=10, sleep=None):
    """Write the planned ends into quarantine.json on the branch: one commit,
    quarantine.json alone, its parent whatever the branch has now, pushed
    without force. The job's checkout (its HEAD, index and files) is not
    touched. -> the number of the attempt that went through, 0 when the
    branch already has every end. Raises PushFailed when every attempt lost
    the race or the remote did not answer."""
    if not plan:
        return 0
    said = ""
    for attempt in range(1, tries + 1):
        if attempt > 1:
            (sleep or time.sleep)(wait * (attempt - 1))
        r = _git(repo, "fetch", "--quiet", remote, branch)
        if r.returncode != 0:
            said = r.stderr
            continue
        base = _must(repo, "rev-parse", "FETCH_HEAD^{commit}").strip()
        new = apply(_must(repo, "show", f"{base}:{PATH}"), plan)
        if new is None:
            return 0
        blob = _must(repo, "hash-object", "-w", "--stdin", input=new).strip()
        commit = _must(repo, "commit-tree", _tree(repo, base, blob), "-p", base, "-m", message(plan), who=True).strip()
        touched = [p for p in _must(repo, "diff", "--name-only", "-z", base, commit).split("\0") if p]
        if touched != [PATH]:
            raise RuntimeError(f"refusing to push: the commit touches more than {PATH} ({', '.join(touched[:3])})")
        r = _git(repo, "push", "--quiet", remote, f"{commit}:refs/heads/{branch}")
        if r.returncode == 0:
            return attempt
        said = r.stderr
    raise PushFailed(f"no push in {tries} attempts: {said.strip()[:300]}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("plan")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--branch", default="main")
    args = ap.parse_args(argv)
    try:
        plan = json.loads(Path(args.plan).read_text())
        attempt = end_on_main(args.repo, plan, args.remote, args.branch)
    except (PushFailed, RuntimeError, ValueError, KeyError, TypeError, OSError) as e:
        print(f"::error::quarantine.json was not changed on {args.branch} ({type(e).__name__}: {str(e)[:300]}). "
              f"This run counted with the new end; the next run that finds the app on sale plans it again",
              file=sys.stderr)
        return 1
    print(f"quarantine.json on {args.branch}: pushed on attempt {attempt}" if attempt else
          f"quarantine.json on {args.branch}: nothing to change")
    return 0


if __name__ == "__main__":
    sys.exit(main())
