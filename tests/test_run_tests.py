"""The runner must find every skill's tests, and must never pass by running none."""
import os
import subprocess
import sys
import tempfile
import unittest

RUNNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "run_tests.py")
PASS = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n"
FAIL = PASS.replace("True)", "False)")
EMPTY = "import unittest\n"
SKIP = PASS.replace("    def test_a", "    @unittest.skip('x')\n    def test_a")


class RunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def skill(self, name, script=True, test=None):
        folder = os.path.join(self.root, "plugins", "devtech", "skills", name)
        os.makedirs(folder)
        self.write(os.path.join(folder, "SKILL.md"), "x")
        if script:
            self.write(os.path.join(folder, "scripts", "tool.py"), "x = 1\n")
        if test is not None:
            self.write(os.path.join(folder, "tests", "test_tool.py"), test)

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def go(self):
        done = subprocess.run(
            [sys.executable, RUNNER, self.root], stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        return done.returncode, done.stdout.decode()

    def test_all_pass(self):
        self.skill("one", test=PASS)
        self.skill("two", test=PASS)
        code, text = self.go()
        self.assertEqual(code, 0, text)
        self.assertIn("one", text)
        self.assertIn("two", text)

    def test_one_failure_fails_the_run_and_the_rest_still_run(self):
        self.skill("a-bad", test=FAIL)
        self.skill("b-good", test=PASS)
        code, text = self.go()
        self.assertEqual(code, 1)
        self.assertIn("FAIL a-bad", text)
        self.assertIn("PASS b-good", text)

    def test_a_script_without_tests_fails(self):
        self.skill("untested")
        code, text = self.go()
        self.assertEqual(code, 1)
        self.assertIn("FAIL untested: has scripts but no tests", text)

    def test_tests_in_a_skill_of_text_are_run(self):
        for name, path in (("odd-name", "test.py"), ("nested", os.path.join("deep", "test_x.py"))):
            with self.subTest(name):
                self.setUp()
                self.skill("one", test=PASS)
                self.skill(name, script=False)
                self.write(os.path.join(self.root, "plugins", "devtech", "skills", name, "tests", path), FAIL)
                code, text = self.go()
                self.assertEqual(code, 1, text)
                self.assertIn("FAIL %s" % name, text)

    def test_a_test_file_that_is_never_loaded_fails(self):
        self.skill("one", test=PASS)
        self.write(os.path.join(self.root, "plugins", "devtech", "skills", "one", "tests", "deep", "test_x.py"), FAIL)
        code, text = self.go()
        self.assertEqual(code, 1, text)

    def test_a_folder_without_a_skill_file_fails(self):
        self.skill("one", test=PASS)
        os.makedirs(os.path.join(self.root, "plugins", "devtech", "skills", "lost", "scripts"))
        code, text = self.go()
        self.assertEqual(code, 1)
        self.assertIn("FAIL lost: has no SKILL.md", text)

    def test_code_outside_scripts_needs_tests(self):
        self.skill("hidden", script=False)
        self.write(os.path.join(self.root, "plugins", "devtech", "skills", "hidden", "helper.sh"), "x")
        self.assertIn("FAIL hidden: has scripts but no tests", self.go()[1])

    def test_a_test_file_that_runs_nothing_fails(self):
        for name, body in (("empty", EMPTY), ("skipped", SKIP)):
            with self.subTest(name):
                self.setUp()
                self.skill(name, test=body)
                code, text = self.go()
                self.assertEqual(code, 1)
                self.assertIn("FAIL %s: no test ran" % name, text)

    def test_a_skill_of_text_only_needs_no_tests(self):
        self.skill("words", script=False)
        self.skill("one", test=PASS)
        code, text = self.go()
        self.assertEqual(code, 0, text)
        self.assertIn("words: text only", text)

    def test_no_skills_at_all_fails(self):
        self.assertEqual(self.go()[0], 1)


if __name__ == "__main__":
    unittest.main()
