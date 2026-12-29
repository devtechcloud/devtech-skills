"""Every skill's text must load, link to files that exist and keep the house style."""
import glob
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = sorted(glob.glob(os.path.join(ROOT, "plugins", "*", "skills", "*")))


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class SkillFiles(unittest.TestCase):
    def each(self, pattern):
        found = [p for s in SKILLS for p in sorted(glob.glob(os.path.join(s, pattern), recursive=True))]
        self.assertTrue(found, pattern)
        for path in found:
            with self.subTest(os.path.relpath(path, ROOT)):
                yield path, read(path)

    def test_the_heading_names_the_skill_and_says_when_to_use_it(self):
        for path, text in self.each("SKILL.md"):
            head = re.match(r"---\nname: ([a-z0-9-]+)\ndescription: (.+)\n(?:disable-model-invocation: true\n)?(?:argument-hint: \".+\"\n)?---\n", text)
            self.assertTrue(head, "needs a name line and a description line")
            self.assertEqual(head.group(1), os.path.basename(os.path.dirname(path)))
            self.assertLessEqual(len(head.group(2)), 1024)
            self.assertIn("Use ", head.group(2))
            self.assertNotRegex(head.group(2), r": | #|^[^A-Za-z0-9]", "YAML would read this as something else")

    def test_council_runs_only_when_typed(self):
        text = read(os.path.join(ROOT, "plugins", "devtech", "skills", "council", "SKILL.md"))
        self.assertIn("\ndisable-model-invocation: true\n", text.split("\n---\n")[0] + "\n")

    def test_links_to_files_lead_somewhere(self):
        for path, text in self.each("**/*.md"):
            for target in re.findall(r"\]\(([^)#\s]+)[^)]*\)", text):
                if not re.match(r"[a-z]+:", target):
                    self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(path), target)), target)

    def test_links_to_a_heading_lead_to_one(self):
        for path, text in self.each("**/*.md"):
            for target, anchor in re.findall(r"\]\((?![a-z]+:)([^)#\s]*)#([^)\s]+)\)", text):
                page = os.path.join(os.path.dirname(path), target) if target else path
                headings = re.findall(r"^#+ (.+)$", read(page), re.M)
                slugs = [re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings]
                self.assertIn(anchor, slugs)

    def test_every_page_can_be_reached_from_the_skill(self):
        for skill in SKILLS:
            linked, waiting = set(), [os.path.join(skill, "SKILL.md")]
            while waiting:
                path = waiting.pop()
                if path in linked or not os.path.isfile(path):
                    continue
                linked.add(path)
                if path.endswith(".md"):
                    waiting += [os.path.normpath(os.path.join(os.path.dirname(path), t)) for t in re.findall(r"\]\(([^)#\s]+)", read(path))]
            for page in glob.glob(os.path.join(skill, "references", "*")):
                with self.subTest(os.path.relpath(page, ROOT)):
                    self.assertIn(page, linked)

    def test_examples_are_json(self):
        for _, text in self.each("references/*.json"):
            json.loads(text)

    def test_no_long_dashes(self):
        for _, text in self.each("**/*.md"):
            self.assertNotRegex(text, "[\u2013\u2014]")


if __name__ == "__main__":
    unittest.main()
