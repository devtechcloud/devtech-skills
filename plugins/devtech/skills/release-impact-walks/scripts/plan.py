#!/usr/bin/env python3
"""Plan targeted browser walks from committed git changes.

Usage: plan.py BASE CANDIDATE --map MAP.json   (run from inside the target repo)

Interface: main(argv) reads two commits and a map file, prints a plan, and
returns 0 on success or 2 on any input or git error. Git is only read.
The plan never runs anything and is not an approval to run anything.
"""
import argparse
import json
import os
import re
import subprocess
import sys

TOP_KEYS = {"version", "walks", "rules", "shared", "ignore", "major_file_count"}
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
MAX_UNRESOLVED_SHOWN = 20


class PlanError(Exception):
    pass


def clean(text):
    """Escape anything that is not plain printable ASCII."""
    return "".join(
        c if c.isascii() and c.isprintable() else "\\u{%x}" % ord(c) for c in str(text)
    )


# ---------------------------------------------------------------- map

def _reject_duplicates(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise PlanError("map has a duplicate key: %s" % clean(key))
        seen[key] = value
    return seen


def _reject_constant(name):
    raise PlanError("map has a non-standard number: %s" % clean(name))


def _exact_object(value, keys, where):
    if not isinstance(value, dict):
        raise PlanError("%s must be an object" % where)
    missing = sorted(keys - set(value))
    extra = sorted(set(value) - keys)
    if missing:
        raise PlanError("%s is missing keys: %s" % (where, clean(", ".join(missing))))
    if extra:
        raise PlanError("%s has unknown keys: %s" % (where, clean(", ".join(extra))))


def _text_list(value, where, allow_empty):
    if not isinstance(value, list) or (not value and not allow_empty):
        raise PlanError("%s must be a%s list" % (where, "" if allow_empty else " non-empty"))
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise PlanError("%s must contain only non-empty strings" % where)
    return value


def compile_glob(pattern, where):
    """Glob to regex. * and ? stay inside one folder, ** crosses folders."""
    if not isinstance(pattern, str) or not pattern.strip():
        raise PlanError("%s has an empty path pattern" % where)
    if pattern.startswith("/") or "\\" in pattern or ".." in pattern.split("/"):
        raise PlanError("%s has a bad path pattern: %s" % (where, clean(pattern)))
    if pattern.endswith("/"):
        pattern += "**"
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out), re.DOTALL)


def _globs(value, where, allow_empty):
    return [compile_glob(p, where) for p in _text_list(value, where, allow_empty)]


def load_map(path):
    """Read and fully validate a map. Raises PlanError on any problem."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(
                handle, object_pairs_hook=_reject_duplicates, parse_constant=_reject_constant
            )
    except OSError as exc:
        raise PlanError("cannot read map: %s" % clean(exc.strerror or exc))
    except ValueError as exc:
        raise PlanError("map is not valid JSON: %s" % clean(exc))
    _exact_object(raw, TOP_KEYS, "map")
    if raw["version"] != 1 or isinstance(raw["version"], bool):
        raise PlanError("map version must be 1")
    major = raw["major_file_count"]
    if not isinstance(major, int) or isinstance(major, bool) or major < 1:
        raise PlanError("major_file_count must be an integer of 1 or more")

    walks = raw["walks"]
    if not isinstance(walks, dict) or not walks:
        raise PlanError("walks must be a non-empty object")
    registry = {}
    for name, walk in walks.items():
        if not NAME_RE.match(name):
            raise PlanError("bad walk name: %s" % clean(name))
        _exact_object(walk, {"title", "steps"}, "walk %s" % name)
        if not isinstance(walk["title"], str) or not walk["title"].strip():
            raise PlanError("walk %s needs a title" % name)
        _text_list(walk["steps"], "steps of walk %s" % name, allow_empty=False)
        registry[name] = walk["title"]

    if not isinstance(raw["rules"], list) or not raw["rules"]:
        raise PlanError("rules must be a non-empty list")
    rules = []
    for n, rule in enumerate(raw["rules"], 1):
        where = "rule %d" % n
        _exact_object(rule, {"paths", "walks"}, where)
        names = _text_list(rule["walks"], where + " walks", allow_empty=False)
        for name in names:
            if name not in registry:
                raise PlanError("%s names an unknown walk: %s" % (where, clean(name)))
        rules.append((_globs(rule["paths"], where, False), names))

    return {
        "walks": registry,
        "rules": rules,
        "shared": _globs(raw["shared"], "shared", True),
        "ignore": _globs(raw["ignore"], "ignore", True),
        "major": major,
    }


# ---------------------------------------------------------------- git

def _git(*args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        done = subprocess.run(
            ["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env
        )
    except OSError as exc:
        raise PlanError("cannot run git: %s" % clean(exc.strerror or exc))
    return done


def _shallow_hint():
    done = _git("rev-parse", "--is-shallow-repository")
    if done.returncode == 0 and done.stdout.strip() == b"true":
        return " This clone is shallow: fetch the full history (git fetch --unshallow) and retry."
    return ""


def _resolve(ref):
    if ref.startswith("-"):
        raise PlanError("not a commit: %s" % clean(ref))
    done = _git("rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}")
    if done.returncode != 0:
        raise PlanError("not a commit in this repo: %s.%s" % (clean(ref), _shallow_hint()))
    return done.stdout.decode("ascii", "replace").strip()


def changed_paths(base, candidate):
    """Return (base_sha, candidate_sha, set of paths). Renames give both sides."""
    base_sha, cand_sha = _resolve(base), _resolve(candidate)
    ancestry = _git("merge-base", "--is-ancestor", base_sha, cand_sha)
    if ancestry.returncode == 1:
        raise PlanError(
            "BASE is not an ancestor of CANDIDATE. Use the commit last released or "
            "the merge base, and make sure CANDIDATE contains it." + _shallow_hint()
        )
    if ancestry.returncode != 0:
        raise PlanError("git could not check ancestry")
    diff = _git(
        "diff", "--name-status", "-z", "-M", "--no-ext-diff", "--no-textconv",
        base_sha, cand_sha, "--",
    )
    if diff.returncode != 0:
        raise PlanError("git diff failed")
    tokens = diff.stdout.split(b"\0")
    if tokens and tokens[-1] == b"":
        tokens.pop()
    paths, i = set(), 0
    while i < len(tokens):
        width = 2 if tokens[i][:1] in (b"R", b"C") else 1
        group = tokens[i + 1 : i + 1 + width]
        if len(group) != width:
            raise PlanError("could not parse git diff output")
        paths.update(p.decode("utf-8", "replace") for p in group)
        i += 1 + width
    return base_sha, cand_sha, paths


# ---------------------------------------------------------------- plan

def _hit(patterns, path):
    return any(p.fullmatch(path) for p in patterns)


def plan(spec, paths):
    """Return {"full", "reasons", "walks", "unresolved"} for a set of paths."""
    wanted, unresolved, shared = set(), [], []
    for path in sorted(paths):
        if _hit(spec["shared"], path):
            shared.append(path)
            continue
        matched = [names for globs, names in spec["rules"] if _hit(globs, path)]
        if matched:
            for names in matched:
                wanted.update(names)
        elif not _hit(spec["ignore"], path):
            unresolved.append(path)
    reasons = []
    if shared:
        reasons.append("%d shared path(s) changed" % len(shared))
    if unresolved:
        reasons.append("%d path(s) match no rule" % len(unresolved))
    if len(paths) >= spec["major"]:
        reasons.append("%d changed paths reach the major limit of %d" % (len(paths), spec["major"]))
    full = bool(reasons)
    chosen = [n for n in spec["walks"] if full or n in wanted]
    return {"full": full, "reasons": reasons, "walks": chosen, "unresolved": unresolved}


def render(spec, result, base_sha, cand_sha, count):
    lines = [
        "base %s candidate %s" % (base_sha[:12], cand_sha[:12]),
        "changed paths: %d" % count,
        "mode: %s" % ("full" if result["full"] else "targeted"),
    ]
    lines += ["reason: " + r for r in result["reasons"]]
    if result["walks"]:
        lines.append("walks to plan (%d):" % len(result["walks"]))
        lines += ["  - %s: %s" % (n, clean(spec["walks"][n])) for n in result["walks"]]
    else:
        lines.append("walks to plan: none")
    unresolved = result["unresolved"]
    if unresolved:
        lines.append("unresolved paths (%d):" % len(unresolved))
        lines += ["  - " + clean(p) for p in unresolved[:MAX_UNRESOLVED_SHOWN]]
        if len(unresolved) > MAX_UNRESOLVED_SHOWN:
            lines.append("  ... and %d more" % (len(unresolved) - MAX_UNRESOLVED_SHOWN))
    if result["full"]:
        lines.append("Full mode: also run the complete CI suite.")
    lines.append("This plan is not approval to run any check against a live environment.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Map committed git changes to browser walks. Read-only."
    )
    parser.add_argument("base", metavar="BASE", help="commit last released, or PR target")
    parser.add_argument("candidate", metavar="CANDIDATE", help="commit proposed to release")
    parser.add_argument("--map", required=True, help="walk map JSON file")
    args = parser.parse_args(argv)
    try:
        spec = load_map(args.map)
        base_sha, cand_sha, paths = changed_paths(args.base, args.candidate)
        print(render(spec, plan(spec, paths), base_sha, cand_sha, len(paths)))
    except PlanError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
