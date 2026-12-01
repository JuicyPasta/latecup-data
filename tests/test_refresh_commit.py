"""refresh's last step commits the address cache, and on Mondays the coverage reports, on top of whatever reached
`main` while the run was building.

On 2026-12-01 at 00:06Z, a Tuesday in UTC, it could not. The coverage reports are written on every run but
staged only on Mondays and on runs started by hand, and `git pull --rebase` will not start while a tracked file
has changes nobody staged. Before every area went live the cache seldom changed on another day; now it changes on
most runs. These tests run the step's own script, as the workflow has it, against a scratch `origin`.
"""
import os
import subprocess
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "refresh.yml"
STEP = "Commit the address cache and the weekly coverage reports"
# nobody's own git settings (a signing key, hooks) in these repositories
QUIET = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def step_script(name=STEP):
    """The `run: |` block of the named step of refresh.yml, as bash gets it."""
    lines = WORKFLOW.read_text().splitlines()
    i = next(n for n, line in enumerate(lines) if line.strip() == f"- name: {name}")
    j = next(n for n in range(i + 1, len(lines)) if lines[n].strip() == "run: |")
    indent = len(lines[j]) - len(lines[j].lstrip()) + 2
    body = []
    for line in lines[j + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        body.append(line[indent:])
    return "\n".join(body).rstrip() + "\n"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env=dict(os.environ, **QUIET)).stdout


def write(repo, files):
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)


@pytest.fixture
def repos(tmp_path):
    """(origin, another clone that pushes while the run builds, the run's own checkout)."""
    origin, other, run = tmp_path / "origin.git", tmp_path / "other", tmp_path / "run"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch", "main", str(origin))
    git(tmp_path, "clone", "--quiet", str(origin), str(other))
    write(other, {"data/addresses.json": '{"addresses": {}}\n', "docs/coverage.md": "Monday's numbers\n",
                  "docs/coverage-us.md": "Monday's numbers\n", "overrides/n1.json": "{}\n"})
    git(other, "add", "-A")
    git(other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "start")
    git(other, "push", "--quiet", "origin", "HEAD:main")
    git(tmp_path, "clone", "--quiet", str(origin), str(run))
    # what the run does before the step: new street addresses, and the coverage reports written again
    write(run, {"data/addresses.json": '{"addresses": {"n2": "42 W 28th St"}}\n', "docs/coverage.md": "today\n",
                "docs/coverage-us.md": "today\n"})
    # and meanwhile somebody pushes a confirmed hour
    write(other, {"overrides/n2.json": "{}\n"})
    git(other, "add", "-A")
    git(other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "Confirm n2")
    git(other, "push", "--quiet", "origin", "HEAD:main")
    return origin, other, run


def run_step(run, weekday, event="push"):
    """The step in bash -e, as Actions runs it, on a day of the week (1 Monday ... 7 Sunday) in UTC."""
    bin_dir = run.parent / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "date").write_text(f'#!/bin/sh\nif [ "$2" = "+%u" ]; then echo {weekday}; else exec /bin/date "$@"; fi\n')
    (bin_dir / "date").chmod(0o755)
    env = dict(os.environ, **QUIET, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", GITHUB_EVENT_NAME=event)
    return subprocess.run(["bash", "-e", "-c", step_script()], cwd=run, env=env, capture_output=True, text=True,
                          timeout=120)


def pushed(origin):
    """The last commit on origin's main: (message, parent's message, files it changes)."""
    log = git(origin, "log", "-2", "--format=%s", "main").splitlines()
    return log[0], log[1], git(origin, "show", "--name-only", "--format=", "main").split()


@pytest.mark.parametrize("weekday", [2, 7])
def test_on_any_other_day_the_cache_goes_on_top_of_what_was_pushed_meanwhile(repos, weekday):
    origin, _other, run = repos
    done = run_step(run, weekday)
    assert done.returncode == 0 and "could not push" not in done.stdout + done.stderr, done.stdout + done.stderr
    message, parent, files = pushed(origin)
    assert message.startswith("Address cache and coverage ") and message.endswith(" [skip ci]")
    assert parent == "Confirm n2" and files == ["data/addresses.json"]
    # the reports wait for Monday
    assert git(origin, "show", "main:docs/coverage.md") == "Monday's numbers\n"


@pytest.mark.parametrize("weekday,event", [(1, "push"), (3, "workflow_dispatch")])
def test_on_monday_or_by_hand_the_reports_go_too(repos, weekday, event):
    origin, _other, run = repos
    done = run_step(run, weekday, event)
    assert done.returncode == 0 and "could not push" not in done.stdout + done.stderr, done.stdout + done.stderr
    message, parent, files = pushed(origin)
    assert parent == "Confirm n2" and files == ["data/addresses.json", "docs/coverage-us.md", "docs/coverage.md"]


def test_no_new_address_is_nothing_to_commit(repos):
    origin, _other, run = repos
    git(run, "checkout", "--", "data/addresses.json")
    done = run_step(run, 2)
    assert done.returncode == 0 and "nothing to commit" in done.stdout
    assert pushed(origin)[0] == "Confirm n2"
