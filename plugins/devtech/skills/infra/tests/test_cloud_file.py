"""The example cloud file must be one an agent can copy safely."""
import json
import os
import re
import unittest

PAGES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references")
GUID = r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"


def read(name):
    with open(os.path.join(PAGES, name), encoding="utf-8") as handle:
        return handle.read()


class CloudFile(unittest.TestCase):
    def setUp(self):
        self.file = json.loads(read("example-cloud.json"))

    def test_test_comes_before_production(self):
        self.assertEqual([e["name"] for e in self.file["environments"]], ["test", "production"])

    def test_the_environments_share_nothing_that_could_mix_them_up(self):
        for key in ("subscription", "subscription_id", "folder"):
            values = [e[key] for e in self.file["environments"]]
            self.assertEqual(len(set(values)), len(values), key)

    def test_ids_are_ids(self):
        for value in [self.file["tenant"]] + [e["subscription_id"] for e in self.file["environments"]]:
            self.assertRegex(value, GUID)

    def test_the_page_explains_exactly_the_keys_in_the_example(self):
        page = read("cloud-file.md")
        rows = set(re.findall(r"^\| `(\w+)` \|", page, re.M))
        self.assertEqual(rows, set(self.file))
        listed = set(re.findall(r"`(\w+)`", re.search(r"^Each environment has .*$", page, re.M).group()))
        for environment in self.file["environments"]:
            self.assertEqual(listed, set(environment))


if __name__ == "__main__":
    unittest.main()
