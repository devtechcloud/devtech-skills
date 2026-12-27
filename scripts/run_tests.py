#!/usr/bin/env python3
"""Run the tests of every skill in this repo.

Usage: run_tests.py [ROOT]

Exit 0 only when at least one skill has tests and every test passed. A skill
with scripts but no tests fails, and so does a skill whose tests all skipped.
"""
import glob
import os
import re
import subprocess
import sys


CODE = (".py", ".sh", ".js", ".mjs", ".ts", ".rb", ".pl", ".ps1")


def check(folder):
    """Return (passed, words, output) for one skill folder. passed is None for text only."""
    if not os.path.isfile(os.path.join(folder, "SKILL.md")):
        return False, "has no SKILL.md", ""
    tests = os.path.join(folder, "tests")
    if not os.path.isdir(tests):
        if any(name.endswith(CODE) for _, _, names in os.walk(folder) for name in names):
            return False, "has scripts but no tests", ""
        return None, "text only", ""
    for place, folders, names in os.walk(tests):
        if place != tests and "__init__.py" not in names and any(re.match(r"test.*\.py$", n) for n in names):
            return False, "tests that are never loaded, in a folder without __init__.py", ""
    done = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", tests],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    output = done.stdout.decode("utf-8", "replace")
    ran = re.findall(r"^Ran (\d+) tests? in", output, re.M)
    skipped = re.findall(r"^(?:OK|FAILED) \(.*?skipped=(\d+)", output, re.M)
    count = int(ran[-1]) - (int(skipped[-1]) if skipped else 0) if ran else 0
    if count < 1:
        return False, "no test ran", output
    return done.returncode == 0, "%d tests ran" % count, output


def main(argv):
    root = argv[1] if len(argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    results = []
    for folder in sorted(filter(os.path.isdir, glob.glob(os.path.join(root, "plugins", "*", "skills", "*")))):
        name = os.path.basename(folder)
        passed, words, output = check(folder)
        results.append(passed)
        if passed is None:
            print("---- %s: %s" % (name, words), flush=True)
            continue
        if not passed:
            print(output)
        print("%s %s: %s" % ("PASS" if passed else "FAIL", name, words), flush=True)
    if True not in results and False not in results:
        print("FAIL: no skill with tests was found")
        return 1
    return 1 if False in results else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
