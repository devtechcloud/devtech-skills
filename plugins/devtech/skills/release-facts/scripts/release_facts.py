#!/usr/bin/env python3
"""Gather what is known about a pull request or a release candidate, and what is missing. It decides nothing.

    release_facts.py pr NUMBER COMMIT          what stands against merging pull request NUMBER at the full commit you reviewed
    release_facts.py facts COMMIT [FOLDER]     the candidate, the changes in it, its checks, the test site, what needs testing,
                                               what each evidence file under FOLDER says, and every gap

Run it inside a full, freshly fetched clone of the project, with `gh` signed in.
Settings: .devtech/project.json in that clone (references/settings.md). Evidence files: references/evidence.md.
Exit 0: every source was read. Exit 2: one was not. NEITHER MEANS READY.

It writes nothing, starts nothing and remembers nothing. Python 3.9, standard library only.
"""
import argparse
import concurrent.futures
import datetime as dt
import http.client
import importlib.util
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

FIRST_LINE = "FACTS ONLY, NOT A VERDICT. Exit 0 means every source was read, 2 means one was not. Neither says that anything may be merged or released."
NOT_SEEN = "This tool does not see: reviews, the owner's yes, or if an evidence file is true"
SETTINGS = ".devtech/project.json"
HEX40 = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
CAUSES = ("product", "script", "data", "environment")
MAX_CHANGES = 100
GIT_READS = (("rev-parse",), ("rev-list",), ("merge-base",), ("ls-tree",), ("hash-object", "--no-filters"), ("ls-remote", "--get-url"))
RERUN_DAYS = 36  # GitHub starts an old run again for 30 days, and a run may wait a few more
PLANNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "release-impact-walks", "scripts", "plan.py")
UNFORESEEN = (OSError, LookupError, TypeError, ValueError, AttributeError, OverflowError, RecursionError, http.client.HTTPException)  # what an answer of another shape raises


class NotRead(Exception):
    """Why a source could not be read, in this tool's own words."""


class Gap(str):
    """A line that is a failure or something missing. Every one is listed again under GAPS."""


def need(condition, why):
    if not condition:
        raise NotRead(why)


def why_not(error):
    if isinstance(error, NotRead):
        return "COULD NOT BE READ: %s" % error
    return "COULD NOT BE READ: an answer of a shape not foreseen (%s)" % type(error).__name__


def quoted(text):
    """Text from outside, on one line and with nothing a terminal would act on."""
    return json.dumps(str(text))


def when(text):
    need(isinstance(text, str), "a time is missing")
    text = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], text)  # Python 3.9 reads 6 digits or none
    value = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    need(value.tzinfo is not None, "a time has no time zone")
    return value


def clock(value):
    return value.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def unique(pairs):
    found = dict(pairs)
    need(len(found) == len(pairs), "a key is said twice")
    return found


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle, object_pairs_hook=unique)


# ---------------------------------------------------------------- settings

def exact(value, keys, where):
    need(isinstance(value, dict), "%s must be an object" % where)
    missing, extra = sorted(set(keys) - set(value)), sorted(set(value) - set(keys))
    need(not missing, "%s has no %s. Write null for what this project has none of" % (where, ", ".join(missing)))
    need(not extra, "%s has keys this tool does not know: %s" % (where, ", ".join(map(quoted, extra))))


def fits(value, pattern, where):
    need(isinstance(value, str) and re.fullmatch(pattern, value) and ".." not in value, "%s is missing or not of the right form" % where)


def check_settings(s):
    exact(s, ("version", "repository", "branch", "ci", "releases", "test_site", "impact_map", "widths"), "the settings file")
    need(type(s["version"]) is int and s["version"] == 1, "version must be 1")
    fits(s["repository"], r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", "repository")
    fits(s["branch"], r"[A-Za-z0-9_][A-Za-z0-9_./-]*", "branch")
    workflow = r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.ya?ml"
    if s["ci"] is not None:
        exact(s["ci"], ("workflow", "required"), "ci")
        fits(s["ci"]["workflow"], workflow, "ci.workflow")
        names = s["ci"]["required"]
        need(isinstance(names, list) and names and all(isinstance(n, str) and n.strip() for n in names), "ci.required must name at least one check")
    if s["releases"] is not None:
        exact(s["releases"], ("tag_prefix",), "releases")
        fits(s["releases"]["tag_prefix"], r"[A-Za-z0-9_./+@-]*", "releases.tag_prefix")
    if s["test_site"] is not None:
        site = s["test_site"]
        exact(site, ("environment", "deploy_workflow", "apps"), "test_site")
        fits(site["environment"], NAME.pattern, "test_site.environment")
        fits(site["deploy_workflow"], workflow, "test_site.deploy_workflow")
        need(isinstance(site["apps"], list) and site["apps"], "test_site.apps must name at least one app")
        for app in site["apps"]:
            exact(app, ("name", "health_url", "build_field"), "an app of test_site")
            fits(app["name"], NAME.pattern, "an app's name")
            fits(app["health_url"], r"https://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9_./-]*)?", "an app's health_url (https, no user or query)")
            fits(app["build_field"], r"[A-Za-z0-9_-]+", "an app's build_field")
    if s["impact_map"] is not None:
        fits(s["impact_map"], r"[A-Za-z0-9_.][A-Za-z0-9_./-]*", "impact_map")
    widths = s["widths"]
    need(isinstance(widths, list) and widths and all(type(w) is int and w > 0 for w in widths), "widths must be a list of whole numbers")
    return s


# ---------------------------------------------------------------- sources

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # a sign-in page elsewhere is not this app's health


class Sources:
    """Everything read from outside. The tests replace this class."""

    def read(self, args):
        env = dict(os.environ, GH_HOST="github.com", GH_PROMPT_DISABLED="1", GIT_OPTIONAL_LOCKS="0")
        try:
            return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, env=env)
        except subprocess.TimeoutExpired:
            raise NotRead("%s did not answer in time" % args[0]) from None
        except OSError:
            raise NotRead("%s could not be started" % args[0]) from None

    def github(self, path):
        """The JSON at a path of GitHub's API, or None when there is none there."""
        need(re.fullmatch(r"repos/[A-Za-z0-9_./?&=+@-]+", path) and "/../" not in path, "not a GitHub path this tool reads")
        done = self.read(["gh", "api", "--method", "GET", path])
        if done.returncode != 0:
            need(b"HTTP 404" in done.stderr, "GitHub did not answer (is gh signed in, and is the commit pushed?)")
            return None
        return json.loads(done.stdout.decode("utf-8"))

    def git(self, *args):
        need(any(args[:len(verb)] == verb for verb in GIT_READS) and "-w" not in args, "not a git command this tool uses")
        done = self.read(["git", *args])
        need(done.returncode == 0, "git %s failed (run this inside a full, freshly fetched clone)" % args[0])
        return done.stdout.decode("utf-8", "replace").strip()

    def holds(self, commit, old):
        code = self.read(["git", "merge-base", "--is-ancestor", old, commit]).returncode
        need(code in (0, 1), "git does not know one of the commits: run git fetch, then try again")
        return code == 0

    def fetch(self, url):
        """(status, body) of a public health address. Sends no credentials and follows no redirect."""
        try:
            with urllib.request.build_opener(NoRedirect).open(url, timeout=15) as answer:
                return answer.status, answer.read(1000000)
        except urllib.error.HTTPError as error:
            return error.code, b""
        except (OSError, http.client.HTTPException):
            raise NotRead("no whole answer") from None

    def plan(self, path, base, commit):
        """(the planner's result, every walk in the map), from the release-impact-walks skill."""
        need(os.path.isfile(PLANNER), "the release-impact-walks skill is not beside this one")
        spec = importlib.util.spec_from_file_location("devtech_plan", PLANNER)
        planner = importlib.util.module_from_spec(spec)
        keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(planner)
        finally:
            sys.dont_write_bytecode = keep
        try:
            walks = planner.load_map(path)
            paths = planner.changed_paths(base, commit)[2] if base else set()
        except planner.PlanError as error:
            raise NotRead(str(error)) from None
        return planner.plan(walks, paths), list(walks["walks"])

    def now(self):
        return dt.datetime.now(dt.timezone.utc)


class Project:
    """The settings, and the reads that need them."""

    def __init__(self, src):
        self.src, self.root = src, src.git("rev-parse", "--show-toplevel")
        self.path = os.path.join(self.root, *SETTINGS.split("/"))
        need(os.path.isfile(self.path), "%s was not found in this clone" % SETTINGS)
        try:
            self.s = check_settings(read_json(self.path))
        except NotRead as error:
            raise NotRead("%s: %s" % (SETTINGS, error)) from None
        except (ValueError, OSError):
            raise NotRead("%s is not JSON this tool can read" % SETTINGS) from None
        self.branch = self.s["branch"]

    def api(self, path):
        return self.src.github("repos/%s/%s" % (self.s["repository"], path))

    def listed(self, path, key):
        """The rows of a list GitHub counts. One that is not whole is refused."""
        rows = []
        for page in range(1, 11):  # GitHub gives 1000 at most
            got = self.api("%s%sper_page=100&page=%d" % (path, "&" if "?" in path else "?", page))
            need(got is not None, "GitHub does not have it")
            rows += got[key]
            if len(rows) >= got["total_count"]:
                return rows
            if not got[key]:
                break
        raise NotRead("GitHub gave only part of a list")

    def deploys(self, workflow):
        """(runs, were all looked at that could still have run lately). An old run can be started again, and keeps its place in the list."""
        since, rows = self.src.now() - dt.timedelta(days=RERUN_DAYS), []
        for page in range(1, 11):  # GitHub gives 1000 at most
            got = self.api("actions/workflows/%s/runs?per_page=100&page=%d" % (workflow, page))
            need(got is not None, "GitHub does not have it")
            new = got["workflow_runs"]
            rows += new
            if len(rows) >= got["total_count"] or (new and min(when(r["created_at"]) for r in new) < since):
                return rows, True
            if not new:
                break
        return rows, False

    def every(self, path):
        """All rows of a list GitHub does not count."""
        rows = []
        for page in range(1, 31):
            got = self.api("%s%sper_page=100&page=%d" % (path, "&" if "?" in path else "?", page))
            need(isinstance(got, list), "GitHub does not have it")
            rows += got
            if len(got) < 100:
                return rows
        raise NotRead("the list is longer than this tool reads")

    def elsewhere(self):
        """Is this a clone of another repository than the settings name?"""
        url = self.src.git("ls-remote", "--get-url", "origin")
        return not re.search(r"[/:]%s(\.git)?/?$" % re.escape(self.s["repository"]), url, re.I)

    def jobs(self, run):
        """The jobs of the newest attempt of one run, so that no other run, attempt or app can stand in for them."""
        found = self.listed("actions/runs/%d/attempts/%d/jobs" % (run["id"], run["run_attempt"]), "jobs")
        need(all(j["run_id"] == run["id"] and j["head_sha"] == run["head_sha"] for j in found), "GitHub answered with the jobs of another run or commit")
        return found

    def tip(self):
        ref = self.api("git/ref/heads/" + self.branch)
        need(ref, "GitHub has no branch %s" % self.branch)
        return ref["object"]["sha"]

    def differs(self, path, commit):
        """What is different about the file in this clone and the one in `commit`: "", "absent" there, or "changed"."""
        there = self.src.git("ls-tree", "--full-tree", commit, "--", path)  # fails when this clone lacks the commit
        here = self.src.git("hash-object", "--no-filters", "--", os.path.join(self.root, *path.split("/")))
        return "absent" if not there else "" if there.split()[2] == here else "changed"


def newest_first(runs):
    """By when the newest attempt began: a run started again keeps its old number."""
    return sorted(runs, key=lambda r: (when(r["run_started_at"]), r["id"]), reverse=True)


def state_of(run):
    return str(run["conclusion"]) if run["status"] == "completed" else "STILL " + run["status"].upper().replace("_", " ")


def told(run):
    return "run %d attempt %d of %s: %s, began %s" % (run["id"], run["run_attempt"], run["head_sha"][:12], state_of(run), clock(when(run["run_started_at"])))


def ended_well(run):
    return run["status"] == "completed" and run["conclusion"] == "success"


def checks_of(project, run):
    """One line for each required check in this run. Only a job that ended in success has passed."""
    jobs, lines = project.jobs(run), []
    for name in project.s["ci"]["required"]:
        mine = [j for j in jobs if j["name"] == name]
        bad = [str(j["conclusion"] or j["status"]) for j in mine if j["conclusion"] != "success"]
        where = "run %d attempt %d" % (run["id"], run["run_attempt"])
        if mine and not bad:
            lines.append("%s: passed (%s)" % (quoted(name), where))
        else:
            lines.append(Gap("%s: NOT PASSED (%s, %s)" % (quoted(name), ", ".join(bad) if mine else "not in it", where)))
    return lines


NO_CI = "NO CI IS SET UP for this project, so no check has passed"


# ---------------------------------------------------------------- pr

def cmd_pr(a, project, out):
    src, against, look, whole = project.src, [], [], True
    pr = project.api("pulls/%d" % a.number)
    need(pr, "that pull request was not found")
    head = pr["head"]["sha"]
    need(HEX40.fullmatch(head), "GitHub gave no head commit")
    out.write("%s #%d at %s\n" % (project.s["repository"], a.number, head))
    against += ["its head is now %s, not the commit you reviewed" % head] * (head != a.commit)
    against += ["it goes into %s, not %s" % (quoted(pr["base"]["ref"]), project.branch)] * (pr["base"]["ref"] != project.branch)
    against += ["it is not open"] * (pr["state"] != "open") + ["it is a draft"] * (pr["draft"] is not False)

    def step(title, read):
        nonlocal whole
        try:
            read()
        except (NotRead, *UNFORESEEN) as error:
            whole = False
            against.append("%s %s" % (title, why_not(error)))

    def merging():
        state = pr["mergeable_state"]
        need(pr["mergeable"] is not None and state != "unknown", "GitHub is still working it out: run this again in a moment")
        against.extend(["it has conflicts"] * (pr["mergeable"] is not True or state == "dirty") + ["GitHub's own rules block it"] * (state == "blocked")
                       + ["GitHub says a check on it failed or has not ended"] * (state == "unstable"))

    def behind():
        by = project.api("compare/%s...%s" % (project.tip(), head))["behind_by"]
        against.extend(["it is %d commits behind %s, so its checks did not run on what would be merged" % (by, project.branch)] * (by != 0))

    def checks():
        if project.s["ci"] is None:
            against.append(NO_CI)
            return
        workflow = project.s["ci"]["workflow"]
        runs = project.listed("actions/workflows/%s/runs?head_sha=%s" % (workflow, head), "workflow_runs")
        runs = newest_first(r for r in runs if r["head_sha"] == head)
        mine = [r for r in runs if r["event"] == "pull_request"]
        if len(mine) > 1:
            twins = sorted({p["number"] for p in project.every("commits/%s/pulls" % head) if p["head"]["sha"] == head} - {a.number})
            against.extend(["#%d has the same head, and GitHub does not say which of its %d runs is for which" % (n, len(mine)) for n in twins])
        latest = [next((r for r in runs if r["event"] == event), None) for event in ("pull_request", "push", "workflow_dispatch")]
        for run in filter(None, latest):
            out.write("%s, %s: %s\n" % (workflow, run["event"], told(run)))
            if not ended_well(run):
                against.append("%s, %s: %s" % (workflow, run["event"], ("ended " if run["status"] == "completed" else "") + state_of(run)))
            lines = checks_of(project, run)
            against.extend(x for x in lines if isinstance(x, Gap))
            out.write("".join("  %s\n" % x for x in lines))
        against.extend(["NO RUN OF %s on this head" % workflow] * (not any(latest)))

    def files():
        found = project.every("pulls/%d/files" % a.number)  # GitHub gives 3000 at most, and a list that long is refused
        names = {n for f in found for n in (f["filename"], f.get("previous_filename")) if n}
        for name in sorted(n for n in names if n.startswith((".github/", ".devtech/")) or n == project.s["impact_map"]):
            look.append("it changes %s, so it may have changed what checks it" % (name if re.fullmatch(r"[A-Za-z0-9_./-]+", name) else quoted(name)))

    def settings():
        how = project.differs(SETTINGS, project.tip())
        look.extend(["these settings are not the ones on %s" % project.branch] * (how == "changed"))
        look.extend(["%s has no settings file, so these settings are not yet agreed there" % project.branch] * (how == "absent"))

    def clone():
        against.extend(["this clone's origin is not %s" % project.s["repository"]] * project.elsewhere())

    step("CLONE", clone)
    step("MERGING", merging)
    step("BEHIND OR NOT", behind)
    step("CHECKS", checks)
    step("FILES", files)
    step("SETTINGS", settings)
    out.write("".join("AGAINST MERGING: %s\n" % x for x in against) + "".join("LOOK YOURSELF: %s\n" % x for x in look))
    if not against:
        out.write("NOTHING FOUND AGAINST MERGING exactly this head (gh pr merge --repo, --match-head-commit)\n")
    out.write(NOT_SEEN + "\n")
    return whole


# ---------------------------------------------------------------- facts: the candidate

def last_release(project):
    """(tag, commit) of the last published release, or (None, None) when none is published yet."""
    prefix = project.s["releases"]["tag_prefix"]
    found = [r for r in project.every("releases") if r["tag_name"].startswith(prefix) and not r["draft"] and not r["prerelease"]]
    if not found:
        return None, None
    tag = max(found, key=lambda r: when(r["published_at"]))["tag_name"]
    fits(tag, r"[A-Za-z0-9_@][A-Za-z0-9_./+@-]*", "the last release's tag")
    ref = project.api("git/ref/tags/" + tag)
    need(ref, "the last release's tag was not found")
    target = ref["object"]
    if target["type"] == "tag":
        target = project.api("git/tags/" + target["sha"])["object"]
    need(target["type"] == "commit" and HEX40.fullmatch(target["sha"]), "the last release's tag is not on a commit")
    return tag, target["sha"]


def candidate(project, commit, got):
    src = project.src
    if project.elsewhere():
        yield Gap("THIS CLONE'S origin IS NOT %s" % project.s["repository"])
    need(src.git("rev-parse", "--is-shallow-repository") == "false", "this clone is shallow: run git fetch --unshallow")
    tip = project.tip()
    if not src.holds(tip, commit):
        yield Gap("IT IS NOT ON %s" % project.branch)
    elif tip != commit:
        yield Gap("%s HAS MOVED ON to %s" % (project.branch, tip[:12]))
    else:
        yield "it is the newest commit of %s" % project.branch
    if project.differs(SETTINGS, commit):
        yield Gap("THE SETTINGS HERE DIFFER FROM THE CANDIDATE'S")
    if project.s["releases"] is None:
        yield "releases: none set up for this project, so every change so far is listed"
    else:
        tag, base = last_release(project)
        if tag is None:
            yield Gap("NO RELEASE IS PUBLISHED YET, so every change so far is listed")
        elif base == commit:
            yield Gap("IT IS THE LAST RELEASE ITSELF, %s" % tag)
        elif not src.holds(commit, base):
            yield Gap("IT DOES NOT HOLD THE LAST RELEASE, %s" % tag)
        else:
            yield "last release %s (%s)" % (tag, base[:12])
        got["base"] = base
    got["known"] = True


def changes(project, commit, got):
    need(got["known"], "the candidate could not be read")
    span = "%s..%s" % (got["base"], commit) if got["base"] else commit
    shas = project.src.git("rev-list", "--first-parent", "--max-count=%d" % (MAX_CHANGES + 1), span).split()
    cut, shas = len(shas) > MAX_CHANGES, shas[:MAX_CHANGES]

    def record(sha):
        """From GitHub's own record of the merge, never from the commit's title."""
        found = project.every("commits/%s/pulls" % sha)
        # A pull request merged by rebase puts several commits on the branch; the record names the last.
        mine = {p["number"] for p in found if p["merged_at"] and p["merge_commit_sha"] in shas and p["base"]["ref"] == project.branch
                and p["base"]["repo"]["full_name"].lower() == project.s["repository"].lower()}
        return "change %s: #%d" % (sha[:12], mine.pop()) if len(mine) == 1 else Gap("change %s: NOT FROM EXACTLY ONE MERGED PULL REQUEST" % sha[:12])

    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        yield from pool.map(record, shas)
    if cut:
        yield Gap("ONLY THE NEWEST %d CHANGES were looked at" % MAX_CHANGES)
    if not shas:
        yield "none"


def ci(project, commit):
    if project.s["ci"] is None:
        yield Gap(NO_CI)
        return
    workflow = project.s["ci"]["workflow"]
    runs = project.listed("actions/workflows/%s/runs?head_sha=%s" % (workflow, commit), "workflow_runs")
    def ours(run):
        """A pull request's run is not the branch's, even from a fork whose branch has the same name. The merge queue tests the commit the branch then gets."""
        if run["event"] == "merge_group":
            return run["head_branch"].startswith("gh-readonly-queue/%s/" % project.branch)
        return run["head_branch"] == project.branch and run["event"] in ("push", "workflow_dispatch", "schedule")
    runs = newest_first(r for r in runs if r["head_sha"] == commit and ours(r))
    if not runs:
        yield Gap("NO RUN OF %s for %s on this commit" % (workflow, project.branch))
        return
    yield (str if ended_well(runs[0]) else Gap)("%s, newest: %s" % (workflow, told(runs[0])))
    yield from ("%s, older: %s" % (workflow, told(r)) for r in runs[1:])
    yield from checks_of(project, runs[0])


def test_site(project, commit, got):
    site = project.s["test_site"]
    if site is None:
        return ["none set up for this project"]
    lines, since = [], None
    strange = project.differs(SETTINGS, project.tip())

    def deploys():
        nonlocal since
        workflow = site["deploy_workflow"]
        runs, all_seen = project.deploys(workflow)
        runs = newest_first(runs)  # of any branch: each one replaces what was there
        if not runs:
            return [Gap("NO DEPLOY RUN of %s" % workflow)]
        new = runs[0]
        said = ["%s, newest: %s" % (workflow, told(new))] + [Gap("NOT EVERY RECENT DEPLOY RUN WAS LOOKED AT, so a newer one may not show")] * (not all_seen)
        beside = [r for r in runs[1:] if r["status"] != "completed" or when(r["updated_at"]) > when(new["run_started_at"])]
        if beside:  # it may have waited in a queue for them, so look at when its first job began
            began = min([when(j["started_at"]) for j in project.jobs(new) if j["started_at"]] or [when(new["run_started_at"])])
            beside = [r for r in beside if r["status"] != "completed" or when(r["updated_at"]) > began]
        said += [Gap("ANOTHER DEPLOY RAN AT THE SAME TIME, so which came last is not known: " + told(r)) for r in beside]
        if new["head_sha"] != commit or not ended_well(new):
            said.append(Gap("THE NEWEST DEPLOY IS NOT A FINISHED, GOOD ONE OF THIS COMMIT"))
        elif not beside and all_seen:
            since = when(new["updated_at"])
        return said

    def app_line(app):
        nonlocal since
        # Settings from a branch nobody has merged must not choose what this machine connects to.
        need(not strange, "these settings are not the ones on %s, so its address was not asked" % project.branch)
        status, body = project.src.fetch(app["health_url"])
        need(status == 200, "it answered %d, not 200" % status)
        try:
            build = json.loads(body.decode("utf-8"), object_pairs_hook=unique)[app["build_field"]]
        except UNFORESEEN:
            raise NotRead("its answer does not give %s" % app["build_field"]) from None
        need(isinstance(build, str) and re.fullmatch(r"[0-9a-f]{12,40}", build), "its build is not 12 or more characters of a commit")
        if commit.startswith(build):
            return "%s: runs this commit" % app["name"]
        since = None
        return Gap("%s: RUNS ANOTHER BUILD, %s" % (app["name"], build[:12]))

    try:
        lines += deploys()
    except (NotRead, *UNFORESEEN) as error:
        lines.append(Gap("TEST SITE " + why_not(error)))
        got["whole"] = False
    for app in site["apps"]:
        try:
            lines.append(app_line(app))
        except (NotRead, *UNFORESEEN) as error:
            lines.append(Gap("%s: %s" % (app["name"], why_not(error))))
            since, got["whole"] = None, False
    got["since"] = since
    return lines


def testing(project, commit, got):
    path = project.s["impact_map"]
    if path is None:
        got["needed"] = []
        return ["impact map: none set up for this project, so this tool cannot say what needs testing"]
    need(got["known"], "the candidate could not be read")
    result, every = project.src.plan(os.path.join(project.root, *path.split("/")), got["base"], commit)
    full = result["full"] or not got["base"]
    got["needed"] = every if full else result["walks"]
    lines = ["mode: %s" % ("full" if full else "targeted")]
    lines += ["reason: %s" % r for r in result["reasons"]] + ["reason: there is no earlier release to compare with"] * (not got["base"])
    if project.differs(path, commit):
        lines.append(Gap("THE IMPACT MAP HERE DIFFERS FROM THE CANDIDATE'S"))
    if full:
        lines.append(Gap("FULL MODE NEEDS THE COMPLETE CI SUITE AS WELL. This tool sees only the workflow in the settings"))
    return lines + ["walks needed: %s" % (", ".join(got["needed"]) or "none")]


# ---------------------------------------------------------------- facts: evidence

EVIDENCE_KEYS = ("format", "version", "check", "build", "environment", "width", "started", "ended", "verdict", "steps", "pictures")


def look(path):
    """What one evidence file says. `verdict` is the file's own word, and nothing here makes it better."""
    d = read_json(path)
    exact(d, EVIDENCE_KEYS, "it")
    need(d["format"] == "devtech-evidence" and type(d["version"]) is int and d["version"] == 1, "it is not a devtech-evidence file of version 1")
    need(isinstance(d["check"], str) and NAME.fullmatch(d["check"]), "its check is not a name this tool can repeat")
    need(isinstance(d["environment"], str) and NAME.fullmatch(d["environment"]), "its environment is not a name this tool can repeat")
    need(isinstance(d["build"], str) and HEX40.fullmatch(d["build"]), "its build is not a full commit")
    need(type(d["width"]) is int and d["width"] > 0, "its width is not a whole number")
    need(d["verdict"] in ("PASS", "FAIL", "BLOCKED"), "its verdict is not PASS, FAIL or BLOCKED")
    need(isinstance(d["steps"], list) and all(isinstance(s, dict) and set(s) == {"name", "ok"} and type(s["ok"]) is bool and isinstance(s["name"], str) and s["name"].strip() for s in d["steps"]), "its steps are not of the right form")
    need(isinstance(d["pictures"], list) and all(isinstance(p, str) and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(png|jpe?g|webp)", p) for p in d["pictures"]), "its pictures are not plain names of png, jpg or webp files")
    start, end = when(d["started"]), when(d["ended"])
    return dict(d, start=start, end=end, span="%s to %s" % (clock(start), clock(end)))


def cause_of(path):
    if not os.path.lexists(path + ".cause"):
        return None
    if os.path.islink(path + ".cause") or not os.path.isfile(path + ".cause"):
        return "not one of the four words"
    with open(path + ".cause", encoding="utf-8", errors="replace") as handle:
        word = handle.read(1000).strip()
    return word if word in CAUSES else "not one of the four words"


def odd_about(f, folder, commit, project, since, now):
    odd, site = [], project.s["test_site"]
    odd += ["ON ANOTHER BUILD, %s" % f["build"][:12]] * (f["build"] != commit)
    if site:
        odd += ["NOT ON %s" % site["environment"]] * (f["environment"] != site["environment"])
        odd += ["this build is not proven on the test site"] * (since is None)
        odd += ["BEFORE THIS BUILD WAS ON THE TEST SITE"] * (since is not None and f["start"] < since)
    bad = sum(not s["ok"] for s in f["steps"])
    odd += ["says %s, but %d of its %d steps did not pass" % (f["verdict"], bad, len(f["steps"]))] * (f["verdict"] == "PASS" and bad > 0)
    odd += ["it has no steps"] * (not f["steps"])
    shots = [(p, os.path.join(folder, p)) for p in f["pictures"]]
    lost = [p for p, at in shots if os.path.islink(at) or not os.path.isfile(at) or not os.path.getsize(at)]
    odd += ["%d of its %d pictures missing" % (len(lost), len(f["pictures"]))] * bool(lost) + ["no pictures"] * (not f["pictures"])
    return odd + ["it ends before it starts"] * (f["end"] < f["start"]) + ["it ends after now"] * (f["end"] > now)


def evidence(project, commit, folder, since):
    """(files read, a reason for each thing in the folder that was not)."""
    read, unread, now = [], [], project.src.now()

    def shut(error):
        unread.append("%s: this folder could not be opened" % quoted(os.path.relpath(error.filename, folder)))
    for place, folders, names in os.walk(folder, onerror=shut):
        folders.sort()
        known = {".DS_Store"}

        def shown(name):
            return quoted(os.path.relpath(os.path.join(place, name), folder))
        for name in sorted(n for n in names if n.endswith(".evidence.json")):
            path = os.path.join(place, name)
            known |= {name, name + ".cause"}
            try:
                need(os.path.isfile(path) and not os.path.islink(path), "it is not a plain file")
                f = look(path)
                f.update(name=shown(name), cause=None, odd=odd_about(f, place, commit, project, since, now))
            except (NotRead, *UNFORESEEN) as error:
                unread.append("%s: %s" % (shown(name), why_not(error)))
                continue
            try:
                f["cause"] = cause_of(path)
            except OSError:  # the failure it belongs to stays
                unread.append("%s: this file could not be opened" % shown(name + ".cause"))
            known |= set(f["pictures"])
            read.append(f)
        unread += ["%s: not a file this tool knows" % shown(n) for n in sorted(set(names) - known)]
        unread += ["%s: a link to another folder" % shown(d) for d in folders if os.path.islink(os.path.join(place, d))]
    return read, unread


def still_missing(project, got):
    """Lines for each needed walk with no passing file of this build, or only one with something odd about it."""
    passed = [f for f in got["files"] if f["verdict"] == "PASS" and f["build"] == got["commit"]]
    lines, some, clean = [], {(f["check"], f["width"]) for f in passed}, {(f["check"], f["width"]) for f in passed if not f["odd"]}
    for walk in got["needed"] or []:
        none = [str(w) for w in project.s["widths"] if (walk, w) not in some]
        odd = [str(w) for w in project.s["widths"] if (walk, w) in some - clean]
        lines += ["%s: no passing file for this build at %s" % (walk, ", ".join(none))] * bool(none)
        lines += ["%s: only a passing file with something odd at %s" % (walk, ", ".join(odd))] * bool(odd)
    return lines


# ---------------------------------------------------------------- facts

def cmd_facts(a, project, out):
    got = {"commit": a.commit, "known": False, "base": None, "since": None, "needed": None, "files": [], "unread": [], "gaps": [], "whole": True}
    need(a.folder is None or os.path.isdir(a.folder), "the evidence folder was not found")

    def part(title, read):
        out.write("\n%s\n" % title)
        lines = []
        try:
            for line in read():  # what was known before a read failed stays
                lines.append(line)
        except (NotRead, *UNFORESEEN) as error:
            lines.append(Gap("%s %s" % (title, why_not(error))))
            got["whole"] = False
        got["gaps"] += [x for x in lines if isinstance(x, Gap)]
        out.write("".join("  %s\n" % x for x in lines))

    def files():
        if a.folder is None:
            return [Gap("no evidence folder was given, so nothing is known about testing")]
        got["files"], got["unread"] = evidence(project, a.commit, a.folder, got["since"])
        lines = []
        for f in got["files"]:
            lines.append(" | ".join([f["name"], f["check"], str(f["width"]), f["span"], "says " + f["verdict"]]
                                    + ["cause given: %s" % f["cause"]] * bool(f["cause"]) + ["ODD: " + "; ".join(f["odd"])] * bool(f["odd"])))
        lines += [Gap("the evidence folder holds no evidence file")] * (not got["files"] and not got["unread"])
        return lines + ["%d files read, %d things not read" % (len(got["files"]), len(got["unread"]))]

    def gaps():
        lines = got["gaps"] + still_missing(project, got)
        for f in got["files"]:
            if f["verdict"] != "PASS":
                more = "cause given: " + f["cause"] if f["cause"] else "NO CAUSE GIVEN"
                more += ": only another commit can put it right" if f["cause"] == "product" else ""
                more += ", and something is odd about it: see its line" if f["odd"] else ""
                lines.append("%s in %s, %s" % (f["verdict"], f["name"], more))
            elif f["odd"]:
                lines.append("%s says PASS, but something is odd about it: see its line" % f["name"])
        absent = [words for key, words in (("releases", "releases"), ("test_site", "test site"), ("impact_map", "impact map")) if project.s[key] is None]
        lines = [str(x) for x in lines] + ["NOT READ: " + x for x in got["unread"]]
        return lines + ["Not set up for this project, so not looked at: " + ", ".join(absent)] * bool(absent) + [NOT_SEEN]

    out.write("%s at %s, read %s\n" % (project.s["repository"], a.commit, clock(project.src.now())))
    part("CANDIDATE", lambda: candidate(project, a.commit, got))
    part("CHANGES", lambda: changes(project, a.commit, got))
    part("CI ON THIS COMMIT", lambda: ci(project, a.commit))
    part("TEST SITE", lambda: test_site(project, a.commit, got))
    part("WHAT NEEDS TESTING", lambda: testing(project, a.commit, got))
    part("EVIDENCE (each file's own word)", files)
    part("GAPS", gaps)
    return got["whole"] and not got["unread"]


def main(argv, src=None, out=None):
    out = out or sys.stdout
    out.write(FIRST_LINE + "\n")
    out.flush()
    parser = argparse.ArgumentParser(prog="release_facts.py", description="Facts and gaps about a pull request or a release candidate. Never a verdict.")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("pr", help="what stands against merging a pull request")
    one.add_argument("number", type=int)
    one.add_argument("commit", help="the full commit you reviewed")
    two = commands.add_parser("facts", help="what is known and missing about a release candidate")
    two.add_argument("commit", help="the full commit of the candidate")
    two.add_argument("folder", nargs="?", help="the evidence folder")
    a = parser.parse_args(argv)
    try:
        need(HEX40.fullmatch(a.commit), "give the full 40-character commit")
        whole = {"pr": cmd_pr, "facts": cmd_facts}[a.command](a, Project(src or Sources()), out)
    except (NotRead, *UNFORESEEN) as error:
        out.write(why_not(error) + "\n")
        whole = False
    return 0 if whole else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
