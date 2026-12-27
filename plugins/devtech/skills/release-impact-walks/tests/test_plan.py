import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "plan.py")
EXAMPLE = os.path.join(HERE, "..", "references", "example-map.json")

GIT_ENV = dict(
    os.environ,
    GIT_CONFIG_GLOBAL=os.devnull,
    GIT_CONFIG_NOSYSTEM="1",
)


def git(repo, *args):
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, env=GIT_ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    )
    return done.stdout.decode().strip()


class PlanCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = os.path.join(self._tmp.name, "repo")
        os.mkdir(self.repo)
        git(self.repo, "init", "-q")
        self.write("README.md", "start\n")
        self.base = self.commit("base")

    def write(self, rel, text="x\n"):
        full = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as handle:
            handle.write(text)

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)
        return git(self.repo, "rev-parse", "HEAD")

    def run_plan(self, base, cand, map_path=EXAMPLE):
        args = [sys.executable, "-I", SCRIPT, base, cand]
        if map_path is not None:
            args += ["--map", map_path]
        done = subprocess.run(
            args, cwd=self.repo, env=GIT_ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        return done.returncode, done.stdout.decode(), done.stderr.decode()

    def plan_for(self, files):
        for rel in files:
            self.write(rel)
        cand = self.commit("change")
        return self.run_plan(self.base, cand)

    def test_targeted_single_area(self):
        code, out, _ = self.plan_for(["web/auth/login.txt"])
        self.assertEqual(code, 0)
        self.assertIn("mode: targeted", out)
        self.assertIn("- sign-in:", out)
        self.assertNotIn("browse-catalogue", out)

    def test_overlapping_rules_combine_without_duplicates(self):
        code, out, _ = self.plan_for(["web/account/a.txt", "web/auth/b.txt", "web/catalogue/search.txt"])
        self.assertEqual(code, 0)
        self.assertEqual(out.count("- sign-in:"), 1)
        self.assertIn("- account-settings:", out)
        self.assertIn("- browse-catalogue:", out)
        self.assertIn("walks to plan (3):", out)

    def test_ignored_only_plans_no_walks(self):
        code, out, _ = self.plan_for(["docs/guide.txt", "NOTES.md"])
        self.assertEqual(code, 0)
        self.assertIn("mode: targeted", out)
        self.assertIn("walks to plan: none", out)

    def test_unknown_path_forces_full_and_is_listed(self):
        code, out, _ = self.plan_for(["web/auth/a.txt", "mystery/file.txt"])
        self.assertEqual(code, 0)
        self.assertIn("mode: full", out)
        self.assertIn("unresolved paths (1):", out)
        self.assertIn("  - mystery/file.txt", out)
        self.assertIn("walks to plan (3):", out)

    def test_shared_path_forces_full(self):
        code, out, _ = self.plan_for(["web/shared/util.txt"])
        self.assertIn("mode: full", out)
        self.assertIn("shared", out)

    def test_major_change_forces_full(self):
        code, out, _ = self.plan_for(["web/auth/f%d.txt" % n for n in range(40)])
        self.assertIn("mode: full", out)
        self.assertIn("major limit", out)

    def test_rename_checks_both_sides(self):
        self.write("web/auth/login.txt", "same content for rename\n" * 5)
        base = self.commit("add")
        os.makedirs(os.path.join(self.repo, "docs"))
        git(self.repo, "mv", "web/auth/login.txt", "docs/login.txt")
        cand = self.commit("move")
        code, out, _ = self.run_plan(base, cand)
        self.assertEqual(code, 0)
        self.assertIn("mode: targeted", out)
        self.assertIn("- sign-in:", out)
        self.assertIn("changed paths: 2", out)

    def test_base_must_be_ancestor(self):
        self.write("web/auth/a.txt")
        cand = self.commit("c1")
        git(self.repo, "checkout", "-q", "-b", "other", self.base)
        self.write("web/auth/b.txt")
        other = self.commit("c2")
        code, _, err = self.run_plan(cand, other)
        self.assertEqual(code, 2)
        self.assertIn("not an ancestor", err)

    def test_bad_refs_are_refused(self):
        code, _, err = self.run_plan("no-such-ref", self.base)
        self.assertEqual(code, 2)
        self.assertIn("not a commit", err)

    def test_shallow_clone_names_the_cause(self):
        self.write("web/auth/a.txt")
        self.commit("c1")
        clone = os.path.join(self._tmp.name, "shallow")
        subprocess.run(
            ["git", "clone", "-q", "--depth", "1", "file://" + self.repo, clone],
            env=GIT_ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
        )
        done = subprocess.run(
            [sys.executable, "-I", SCRIPT, self.base, "HEAD", "--map", EXAMPLE],
            cwd=clone, env=GIT_ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(done.returncode, 2)
        self.assertIn("shallow", done.stderr.decode())

    def test_control_characters_are_escaped(self):
        code, out, _ = self.plan_for(["evil/\x1b[31mred.txt"])
        self.assertEqual(code, 0)
        self.assertNotIn("\x1b", out)
        self.assertIn("\\u{1b}", out)

    def test_unresolved_list_is_capped(self):
        code, out, _ = self.plan_for(["zz/f%d.txt" % n for n in range(25)])
        self.assertIn("unresolved paths (25):", out)
        self.assertIn("... and 5 more", out)

    def test_map_is_mandatory(self):
        code, _, err = self.run_plan(self.base, self.base, map_path=None)
        self.assertEqual(code, 2)
        self.assertIn("--map", err)

    def test_repo_is_not_changed(self):
        before = git(self.repo, "status", "--porcelain")
        self.plan_for(["web/auth/a.txt"])
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertEqual(before, "")


class MapValidation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._maps = tempfile.TemporaryDirectory()
        self.addCleanup(self._maps.cleanup)
        self.repo = self._tmp.name
        git(self.repo, "init", "-q")
        with open(os.path.join(self.repo, "a.txt"), "w") as handle:
            handle.write("a\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "one")
        self.head = git(self.repo, "rev-parse", "HEAD")
        with open(EXAMPLE) as handle:
            self.good = json.load(handle)

    def run_map(self, text):
        path = os.path.join(self._maps.name, "map.json")
        with open(path, "w") as handle:
            handle.write(text)
        done = subprocess.run(
            [sys.executable, "-I", SCRIPT, self.head, self.head, "--map", path],
            cwd=self.repo, env=GIT_ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return done.returncode, done.stderr.decode()

    def assert_refused(self, data, fragment):
        code, err = self.run_map(data if isinstance(data, str) else json.dumps(data))
        self.assertEqual(code, 2, err)
        self.assertIn(fragment, err)

    def test_example_map_is_valid(self):
        code, err = self.run_map(json.dumps(self.good))
        self.assertEqual(code, 0, err)

    def test_every_top_level_key_is_required(self):
        for key in self.good:
            data = dict(self.good)
            del data[key]
            self.assert_refused(data, "missing keys")

    def test_unknown_top_level_key(self):
        self.assert_refused(dict(self.good, extra=1), "unknown keys")

    def test_empty_walk_registry(self):
        self.assert_refused(dict(self.good, walks={}), "walks must be a non-empty object")

    def test_unknown_walk_in_rule(self):
        data = dict(self.good, rules=[{"paths": ["a/**"], "walks": ["ghost"]}])
        self.assert_refused(data, "unknown walk: ghost")

    def test_empty_rules(self):
        self.assert_refused(dict(self.good, rules=[]), "rules must be")

    def test_walk_missing_steps(self):
        walks = {"w": {"title": "T"}}
        data = dict(self.good, walks=walks, rules=[{"paths": ["a"], "walks": ["w"]}])
        self.assert_refused(data, "missing keys")

    def test_bad_version_and_major(self):
        self.assert_refused(dict(self.good, version=2), "version")
        self.assert_refused(dict(self.good, major_file_count=0), "major_file_count")
        self.assert_refused(dict(self.good, major_file_count=True), "major_file_count")

    def test_bad_patterns(self):
        for pattern in ("/abs", "a/../b"):
            data = dict(self.good, shared=[pattern])
            self.assert_refused(data, "pattern")

    def test_malformed_json_and_duplicates(self):
        self.assert_refused("{not json", "not valid JSON")
        self.assert_refused('{"version": 1, "version": 1}', "duplicate key")
        self.assert_refused('{"version": NaN}', "non-standard")

    def test_missing_map_file(self):
        done = subprocess.run(
            [sys.executable, "-I", SCRIPT, self.head, self.head, "--map",
             os.path.join(self.repo, "nope.json")],
            cwd=self.repo, env=GIT_ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(done.returncode, 2)
        self.assertIn("cannot read map", done.stderr.decode())


if __name__ == "__main__":
    unittest.main()
