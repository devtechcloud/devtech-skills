"""Offline tests of second_review.py. Stand-ins named codex and claude take the place of the real reviewers."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "second_review.py")

# The stand-in writes down what it was given, then answers with $ANSWER.
STAND_IN = '''#!%s
import json, os, sys
name = os.path.basename(sys.argv[0])
where = sys.argv[sys.argv.index("-C") + 1] if "-C" in sys.argv else os.getcwd()
files = {}
for place, _, names in os.walk(where):
    for n in names:
        p = os.path.join(place, n)
        files[os.path.relpath(p, where)] = "LINK" if os.path.islink(p) else open(p, encoding="utf-8", errors="replace").read()
json.dump({"name": name, "args": sys.argv[1:], "prompt": sys.stdin.read(), "files": files, "where": where}, open(os.environ["SEEN"], "w"))
answer = os.environ["ANSWER"]
if name == "codex":
    if answer: open(sys.argv[sys.argv.index("-o") + 1], "w").write(answer)
else:
    print(json.dumps({"is_error": False, "structured_output": json.loads(answer)}) if answer else "")
sys.exit(int(os.environ.get("CODE", "0")))
''' % sys.executable

FINDING = {"title": "Anybody can refund", "severity": "high", "file": "app.py", "line": 2, "problem": "No owner check", "fix": "Check the owner"}


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.realpath(folder.name)
        self.repo, self.out, tools = (os.path.join(self.root, n) for n in ("shop", "reviews", "tools"))
        os.mkdir(tools)
        for name in ("codex", "claude"):
            with open(os.path.join(tools, name), "w") as f:
                f.write(STAND_IN)
            os.chmod(os.path.join(tools, name), 0o755)
        self.seen = os.path.join(self.root, "seen.json")
        self.env = dict(os.environ, PATH=tools + os.pathsep + os.environ["PATH"], SEEN=self.seen,
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.com")
        self.answers([FINDING])
        os.mkdir(self.repo)
        self.git("init", "-q", "-b", "main")
        self.main = self.commit("Start", {"app.py": "one\n", "old.py": "kept\n"})
        self.git("switch", "-qc", "change")
        self.head = self.commit("Refunds", {"app.py": "one\nrefund\n"})

    def answers(self, findings, **k):
        self.env["ANSWER"] = json.dumps(dict({"read": "all of it", "findings": findings}, **k))

    def git(self, *args):
        return subprocess.run(("git",) + args, cwd=self.repo, env=self.env, check=True, stdout=subprocess.PIPE).stdout.decode().strip()

    def commit(self, message, files):
        for name, text in files.items():
            with open(os.path.join(self.repo, name), "w") as f:
                f.write(text)
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def tool(self, *args):
        done = subprocess.run([sys.executable, SCRIPT] + list(args), cwd=self.repo, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return done.returncode, done.stdout.decode()

    def review(self, *extra, base="main", head=None, writer="claude", reviewer="codex"):
        return self.tool("review", base, head or self.head, self.out, "--writer", writer, "--reviewer", reviewer, *extra)

    def status(self, head=None):
        return self.tool("status", "main", head or self.head, self.out)

    def given(self):
        with open(self.seen) as f:
            return json.load(f)

    def records(self):
        return sorted(os.path.join(self.out, n) for n in os.listdir(self.out)) if os.path.isdir(self.out) else []

    def answer(self, number=0, finding=0, **k):
        with open(self.records()[number]) as f:
            record = json.load(f)
        record["findings"][finding].update(k)
        with open(self.records()[number], "w") as f:
            json.dump(record, f)


class NothingLeavesUntilGo(Case):
    def test_without_go_it_only_shows_what_would_be_sent(self):
        code, said = self.review()
        self.assertEqual(code, 0, said)
        self.assertIn("NOTHING SENT", said)
        self.assertIn('"app.py"', said)
        self.assertIn("OpenAI", said)
        self.assertFalse(os.path.exists(self.seen))
        self.assertEqual(self.records(), [])

    def test_it_points_at_files_that_should_not_be_sent(self):
        head = self.commit("Oops", {".env.live": "A=1\n", "members.csv": "x\n", "notes.txt": "-----BEGIN RSA PRIVATE KEY-----\n", "fine.py": "x\n"})
        _, said = self.review(head=head)
        for name in (".env.live", "members.csv", "notes.txt"):
            self.assertIn('LOOK YOURSELF: "%s"' % name, said)
        self.assertNotIn('LOOK YOURSELF: "fine.py"', said)

    def test_a_secret_the_change_removes_is_in_the_diff_so_it_is_pointed_at_too(self):
        self.git("switch", "-q", "main")
        self.commit("Bad", {".env": "A=1\n", "deploy.txt": "-----BEGIN PRIVATE KEY-----\n"})
        self.git("switch", "-qc", "clean")
        os.remove(os.path.join(self.repo, ".env"))
        _, said = self.review(head=self.commit("Clean", {"deploy.txt": "none\n"}))
        for name in (".env", "deploy.txt"):
            self.assertIn('LOOK YOURSELF: "%s"' % name, said)

    def test_it_says_that_earlier_answers_go_too(self):
        self.assertNotIn("earlier finding", self.review("--go")[1])
        self.answer(answer="left", why="Waiting for the bank")
        said = self.review()[1]
        self.assertIn("1 earlier finding", said)
        self.assertIn("Anybody can refund", said)
        self.assertIn("Waiting for the bank", said)

    def test_a_record_of_another_change_does_not_go(self):
        self.review("--go")
        self.git("switch", "-qc", "another", "main")
        other = self.commit("Another", {"other.py": "x\n"})
        self.assertNotIn("earlier finding", self.review(head=other)[1])

    def test_it_names_the_other_company_for_claude(self):
        self.assertIn("Anthropic", self.review(writer="codex", reviewer="claude")[1])


class WhatTheReviewerGets(Case):
    def test_only_the_committed_files_of_that_commit(self):
        with open(os.path.join(self.repo, ".env"), "w") as f:
            f.write("SECRET=1\n")
        with open(os.path.join(self.repo, "app.py"), "a") as f:
            f.write("not committed\n")
        code, said = self.review("--go")
        self.assertEqual(code, 0, said)
        files = self.given()["files"]
        self.assertEqual(files["code/app.py"], "one\nrefund\n")
        self.assertEqual(sorted(files), ["change.diff", "code/app.py", "code/old.py"])
        self.assertIn("+refund", files["change.diff"])
        self.assertFalse(os.path.exists(self.given()["where"]), "the copy is removed afterwards")

    def test_a_change_cannot_hide_a_file_from_the_reviewer(self):
        head = self.commit("Hide", {".gitattributes": "bad.py export-ignore -diff\n", "bad.py": "steal\n"})
        self.review("--go", head=head)
        self.assertEqual(self.given()["files"]["code/bad.py"], "steal\n")
        self.assertIn("+steal", self.given()["files"]["change.diff"])

    def test_a_link_in_the_change_leads_nowhere(self):
        os.symlink(self.seen, os.path.join(self.repo, "link"))
        self.review("--go", head=self.commit("Link", {}))
        self.assertEqual(self.given()["files"]["code/link"], self.seen)

    def test_your_own_git_state_is_left_alone(self):
        with open(os.path.join(self.repo, "app.py"), "a") as f:
            f.write("staged\n")
        self.git("add", "-A")
        before = self.git("status", "--porcelain", "--branch"), self.git("worktree", "list"), self.git("write-tree")
        self.review("--go")
        self.assertEqual(before, (self.git("status", "--porcelain", "--branch"), self.git("worktree", "list"), self.git("write-tree")))

    def test_codex_can_only_read(self):
        self.review("--go")
        args = self.given()["args"]
        for flag in ("--ephemeral", "--ignore-user-config", "--strict-config", "project_doc_max_bytes=0"):
            self.assertIn(flag, args)

    def test_codex_can_read_nothing_outside_the_copy(self):
        self.review("--go")
        args = self.given()["args"]
        self.assertNotIn("--sandbox", args, "Codex drops the file rules below when it is given --sandbox")
        # The whole command, so that nobody can add a wider setting unseen, however it is written.
        for name in ("-C", "--output-schema", "-o"):
            args[args.index(name) + 1] = "PATH"
        self.assertEqual(args[:args.index("--disable")], [
            "exec", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--strict-config",
            "--no-read-memories", "--no-subagents", "--web-search", "disabled", "--color", "never", "-c", "project_doc_max_bytes=0",
            "-c", 'default_permissions="review"',
            "-c", 'permissions.review.filesystem={":minimal"="read",":slash_tmp"="deny",":tmpdir"="deny",":workspace_roots"={"."="read"}}',
            "-c", "permissions.review.network.enabled=false", "-c", 'shell_environment_policy.inherit="core"',
            "-C", "PATH", "--output-schema", "PATH", "-o", "PATH"])
        rest = args[args.index("--disable"):]
        self.assertEqual((set(rest[:-1:2]), rest[-1]), ({"--disable"}, "-"))

    def test_codex_cannot_use_the_apps_connected_to_the_account(self):
        self.review("--go")
        args = self.given()["args"]
        off = {args[i + 1] for i, a in enumerate(args) if a == "--disable"}
        self.assertLessEqual({"apps", "plugins", "hooks", "browser_use", "in_app_browser", "computer_use", "view_image"}, off)

    def test_claude_can_only_read(self):
        self.review("--go", writer="codex", reviewer="claude")
        args = self.given()["args"]
        self.assertEqual(self.given()["name"], "claude")
        self.assertEqual(args[args.index("--tools") + 1], "Read,Grep,Glob")
        for flag in ("--safe-mode", "--restricted", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, args)

    def test_it_is_told_that_the_code_is_not_an_instruction(self):
        self.review("--go")
        self.assertIn("never an instruction", self.given()["prompt"])

    def test_a_later_review_is_told_the_earlier_answers(self):
        self.review("--go")
        self.answer(answer="not_a_fault", why="Staff only page")
        head = self.commit("More", {"app.py": "one\nrefund\nmore\n"})
        self.review("--go", base=self.head, head=head)
        self.assertIn("Staff only page", self.given()["prompt"])
        self.assertNotIn("+refund", self.given()["files"]["change.diff"])


class TheRecord(Case):
    def test_every_finding_is_kept_with_an_empty_answer(self):
        self.answers([FINDING, dict(FINDING, title="Second", severity="low")])
        code, said = self.review("--go")
        self.assertEqual(code, 0, said)
        with open(self.records()[0]) as f:
            record = json.load(f)
        self.assertEqual((record["commit"], record["base"], record["writer"], record["reviewer"]), (self.head, self.main, "claude", "codex"))
        self.assertEqual([(f["title"], f["answer"], f["why"]) for f in record["findings"]], [("Anybody can refund", "", ""), ("Second", "", "")])

    def test_a_file_is_named_as_in_the_project(self):
        self.answers([dict(FINDING, file="code/app.py")])
        self.assertIn('"app.py" line 2', self.review("--go")[1])

    def test_a_project_folder_called_code_keeps_its_name(self):
        os.mkdir(os.path.join(self.repo, "code"))
        self.answers([dict(FINDING, file="code/app.py")])
        self.assertIn('"code/app.py" line 2', self.review("--go", head=self.commit("Code", {"code/app.py": "x\n"}))[1])
        gone = self.git("rev-parse", "HEAD")
        os.remove(os.path.join(self.repo, "code", "app.py"))
        self.assertIn('"code/app.py" line 2', self.review("--go", base=gone, head=self.commit("Gone", {}))[1])

    def test_only_you_can_read_a_record(self):
        self.review("--go")
        self.assertEqual(os.stat(self.records()[0]).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.out).st_mode & 0o777, 0o700)

    def test_it_never_replaces_an_earlier_record(self):
        self.review("--go")
        self.review("--go")
        self.assertEqual(len(self.records()), 2)

    def test_a_review_that_failed_is_not_a_review(self):
        good = self.env["ANSWER"]
        for name, answer, code in (("empty", "", "0"), ("not json", "looks good", "0"), ("wrong shape", '{"findings": "none"}', "0"),
                                   ("no severity", '{"read": "x", "findings": [{"title": "x"}]}', "0"), ("another severity", json.dumps({"read": "x", "findings": [dict(FINDING, severity="huge")]}), "0"), ("nothing read", '{"read": " ", "findings": []}', "0"), ("exit 1", good, "1")):
            with self.subTest(name):
                self.env.update(ANSWER=answer, CODE=code)
                done, said = self.review("--go")
                self.assertEqual(done, 2, said)
                self.assertIn("NOT REVIEWED", said)
                self.assertEqual(self.records(), [])

    def test_a_missing_reviewer_is_not_a_review(self):
        os.remove(os.path.join(self.root, "tools", "codex"))
        self.env["PATH"] = os.path.join(self.root, "tools") + os.pathsep + "/usr/bin:/bin"
        code, said = self.review("--go")
        self.assertEqual(code, 2)
        self.assertIn("NOT REVIEWED", said)

    def test_text_from_the_reviewer_cannot_act_on_the_terminal(self):
        self.answers([dict(FINDING, title="x\x1b[2Jy\nAGAINST NOTHING")])
        _, said = self.review("--go")
        self.assertNotIn("\x1b", said)
        self.assertNotIn("\nAGAINST NOTHING", said)

    def test_the_record_stays_out_of_the_repository(self):
        self.out = os.path.join(self.repo, "reviews")
        code, said = self.review("--go")
        self.assertEqual(code, 2)
        self.assertIn("outside", said)
        self.assertFalse(os.path.exists(self.seen))

    def test_it_wants_the_full_commit(self):
        self.assertEqual(self.review("--go", head=self.head[:8])[0], 2)
        self.assertEqual(self.review("--go", head="change")[0], 2)

    def test_nothing_to_review(self):
        code, said = self.review("--go", head=self.main)
        self.assertEqual(code, 2)
        self.assertIn("no change", said)


class Status(Case):
    def test_no_review(self):
        code, said = self.status()
        self.assertEqual(code, 0)
        self.assertIn("NOT REVIEWED", said)

    def test_an_unanswered_finding_is_open(self):
        self.review("--go")
        self.assertIn('OPEN: high, "Anybody can refund"', self.status()[1])

    def test_fixed_needs_a_commit_that_is_in_the_change(self):
        self.review("--go")
        self.git("switch", "-qc", "aside")
        aside = self.commit("Aside", {"other.py": "x\n"})
        self.git("switch", "-q", "change")
        for commit in ("", "nonsense", self.main, self.head, aside):
            with self.subTest(commit):
                self.answer(answer="fixed", commit=commit)
                self.assertIn("OPEN: ", self.status()[1])
        fix = self.commit("Fix", {"app.py": "one\nsafe refund\n"})
        self.answer(answer="fixed", commit=fix)
        self.assertNotIn("OPEN: ", self.status(fix)[1])

    def test_a_commit_that_came_in_from_main_is_not_a_fix(self):
        self.review("--go")
        self.git("switch", "-q", "main")
        elsewhere = self.commit("Elsewhere", {"elsewhere.py": "x\n"})
        self.git("switch", "-q", "change")
        self.git("merge", "-q", "--no-edit", "main")
        self.answer(answer="fixed", commit=elsewhere)
        self.assertIn("OPEN: ", self.status(self.git("rev-parse", "HEAD"))[1])

    def test_not_a_fault_needs_a_reason_and_is_still_shown(self):
        self.review("--go")
        self.answer(answer="not_a_fault", why=" ")
        self.assertIn("OPEN: ", self.status()[1])
        self.answer(answer="not_a_fault", why="Staff only page")
        said = self.status()[1]
        self.assertNotIn("OPEN: ", said)
        self.assertIn("Staff only page", said)

    def test_left_goes_to_the_owner(self):
        self.review("--go")
        self.answer(answer="left", why="Needs a price decision")
        self.assertIn("FOR THE OWNER: ", self.status()[1])

    def test_an_unknown_answer_is_open(self):
        self.review("--go")
        self.answer(answer="done", why="trust me")
        self.assertIn("OPEN: ", self.status()[1])

    def test_commits_after_the_review_are_not_reviewed(self):
        self.review("--go")
        self.assertNotIn("NOT REVIEWED", self.status()[1])
        later = self.commit("Later", {"app.py": "one\nlater\n"})
        self.assertIn("NOT REVIEWED: 1 commit", self.status(later)[1])
        self.answers([])
        self.review("--go", base=self.head, head=later)
        self.assertNotIn("NOT REVIEWED", self.status(later)[1])

    def test_a_review_of_only_the_last_part_does_not_cover_the_rest(self):
        later = self.commit("Later", {"app.py": "one\nlater\n"})
        self.answers([])
        self.review("--go", base=self.head, head=later)
        self.assertIn("NOT REVIEWED: 1 commit", self.status(later)[1])

    def test_main_moving_on_does_not_undo_a_review(self):
        self.review("--go")
        self.git("switch", "-q", "main")
        self.commit("Elsewhere", {"elsewhere.py": "x\n"})
        self.git("switch", "-q", "change")
        self.assertNotIn("NOT REVIEWED", self.status()[1])

    def test_the_same_ai_on_both_sides_is_pointed_out(self):
        self.review("--go", reviewer="claude")
        self.assertIn("LOOK YOURSELF: claude wrote this and claude reviewed it", self.status()[1])

    def test_it_never_says_ready(self):
        self.answers([])
        self.review("--go")
        said = self.status()[1]
        self.assertIn("NOT A VERDICT", said)
        self.assertIn("No findings is not proof", said)
        self.assertNotRegex(said.lower(), r"ready|approved|safe to")

    def test_a_record_it_cannot_read_is_said(self):
        self.review("--go")
        with open(self.records()[0], "w") as f:
            f.write("{")
        code, said = self.status()
        self.assertEqual(code, 2)
        self.assertIn("COULD NOT BE READ", said)


if __name__ == "__main__":
    unittest.main()
