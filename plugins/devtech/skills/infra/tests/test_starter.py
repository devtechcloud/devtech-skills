"""The starter, run against stand-ins for Azure, GitHub and the state store. Nothing real is touched."""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

STARTER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "starter")
TEST_ID = "11111111-1111-1111-1111-111111111111"
LIVE_ID = "22222222-2222-2222-2222-222222222222"
TENANT = "33333333-3333-3333-3333-333333333333"
SECRET = "correct-horse"

AZ = r'''#!/usr/bin/env python3
import json, os, shutil, sys
args = sys.argv[1:]
with open(os.environ["FAKE"] + "/calls", "a") as log:
    log.write(json.dumps(["az"] + args) + "\n")
def value(flag):
    return args[args.index(flag) + 1]
if args[:3] in (["storage", "blob", "upload"], ["storage", "blob", "download"]):
    blob = os.path.join(os.environ["FAKE"], "store", value("--container-name"), value("--name"))
    if args[2] == "upload":
        if os.path.exists(blob):
            sys.exit("the blob exists")
        os.makedirs(os.path.dirname(blob), exist_ok=True)
        shutil.copy(value("--file"), blob)
    else:
        shutil.copy(blob, value("--file"))
elif args[:2] == ["account", "show"]:
    print(os.environ["ACCOUNT"].replace("|", "\n"))
elif args[:3] == ["ad", "signed-in-user", "show"]:
    print("me-id")
elif args[:3] == ["identity", "federated-credential", "show"]:
    print(os.environ.get("TRUSTED", ""))
elif args[:3] == ["role", "definition", "list"]:
    print(os.environ.get("ROLE_ALLOWS", ""))
elif args[:4] == ["storage", "account", "management-policy", "show"]:
    print(os.environ.get("HAS_RULES", ""))
elif args[:2] == ["identity", "show"]:
    print(value("--name") + "-" + value("--query"))
elif args[0] == "rest" and value("--method") == "get" and not os.environ.get("HAS_BUDGET"):
    sys.exit(os.environ.get("BUDGET_SAYS", "Not Found(404)"))
elif args[0] == "rest":
    sys.exit(0 if os.environ.get("HAS_BUDGET") or value("--method") == "put" and not os.environ.get("NEW") else 1)
'''
GH = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
with open(os.environ["FAKE"] + "/calls", "a") as log:
    log.write(json.dumps(["gh"] + args) + "\n")
if args[0] == "variable" or "--method" in args:
    sys.exit(0)
for part, answer in json.loads(os.environ["GITHUB_SAYS"]).items():
    if part in args[1]:
        sys.exit(subprocess.run(["jq", "-r", args[args.index("--jq") + 1]], input=json.dumps(answer).encode()).returncode)
sys.exit("not found")
'''
# The real Terraform, with a file for its state, so that only the azurerm store is left out.
TERRAFORM = r'''#!/usr/bin/env python3
import os, sys
os.execv(os.environ["REAL_TERRAFORM"], ["terraform"] + [a for a in sys.argv[1:] if not a.startswith("-backend-config=")])
'''


def need(tool):
    path = shutil.which(tool)
    if not path and not os.environ.get("CI"):
        raise unittest.SkipTest(tool + " is not installed")
    assert path, tool + " is needed to test the starter"
    return path


class Starter(unittest.TestCase):
    def setUp(self):
        need("jq")
        self.box = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.box)
        self.repo = os.path.join(self.box, "repo")
        shutil.copytree(STARTER, self.repo, ignore=shutil.ignore_patterns(".terraform"))
        bin_folder = os.path.join(self.box, "bin")
        os.mkdir(bin_folder)
        for name, text in (("az", AZ), ("gh", GH), ("terraform", TERRAFORM)):
            path = os.path.join(bin_folder, name)
            with open(path, "w") as handle:
                handle.write(text)
            os.chmod(path, 0o755)
        self.env = dict(os.environ, FAKE=self.box, PATH=bin_folder + os.pathsep + os.environ["PATH"], WAIT="0",
                        STATE_ACCOUNT="shopstate", GITHUB_STEP_SUMMARY=os.path.join(self.box, "summary"), GITHUB_OUTPUT=os.path.join(self.box, "output"))

    def run_it(self, script, *args, **env):
        done = subprocess.run([os.path.join(self.repo, "infra", script)] + list(args), env=dict(self.env, **env),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return done.returncode, done.stdout.decode()

    def read(self, *parts):
        with open(os.path.join(self.box, *parts), encoding="utf-8", errors="replace") as handle:
            return handle.read()

    def write(self, name, text):
        with open(os.path.join(self.repo, name), "w") as handle:
            handle.write(text)

    def calls(self):
        path = os.path.join(self.box, "calls")
        return [json.loads(line) for line in self.read("calls").splitlines()] if os.path.exists(path) else []

    def fill_in(self):
        path = os.path.join(self.repo, ".devtech", "cloud.json")
        with open(path) as handle:
            cloud = json.load(handle)
        cloud["tenant"] = TENANT
        for environment, name, number in zip(cloud["environments"], ("shop-test", "shop-production"), (TEST_ID, LIVE_ID)):
            environment.update(subscription=name, subscription_id=number)
            self.write(environment["folder"] + "/terraform.tfvars", 'subscription_id = "%s"\nproject         = "shop"\n' % number)
        self.write(".devtech/cloud.json", json.dumps(cloud))
        workflow = self.read("repo", ".github", "workflows", "apply-production.yml")
        self.write(".github/workflows/apply-production.yml", workflow.replace("CHANGE-ME", "boss"))
        self.write(".github/CODEOWNERS", self.read("repo", ".github", "CODEOWNERS").replace("CHANGE-ME", "boss"))


class PlanAndApply(Starter):
    def setUp(self):
        super().setUp()
        self.env["REAL_TERRAFORM"] = need("terraform")
        need("sha256sum")
        self.code('input = "%s"' % SECRET)
        self.env.update(ENVIRONMENT="test", GITHUB_RUN_ID="7", GITHUB_RUN_ATTEMPT="1")

    def code(self, line):
        for old in glob.glob(os.path.join(self.repo, "infra", "test", ".terraform.lock.hcl")):
            os.remove(old)
        self.write("infra/test/terraform.tfvars", "")
        self.write("infra/test/main.tf", 'resource "terraform_data" "thing" {\n  %s\n}\noutput "o" {\n  value = terraform_data.thing.output\n}\n' % line)

    def plan(self):
        status, output = self.run_it("scripts/plan.sh")
        self.assertEqual(status, 0, output)
        self.assertNotIn(SECRET, output)
        self.assertEqual(self.calls()[0][1:3], ["account", "get-access-token"])
        return re.search(r"SHA-256: ([0-9a-f]{64})", self.read("summary")).group(1)

    def apply(self, sha, **env):
        return self.run_it("scripts/apply.sh", **dict({"RUN_ID": "7", "ATTEMPT": "1", "SHA256": sha}, **env))

    def state(self):
        path = os.path.join(self.repo, "infra", "test", "terraform.tfstate")
        return self.read(path) if os.path.exists(path) else ""

    def test_the_plan_that_was_read_is_applied_and_no_value_is_shown(self):
        sha = self.plan()
        summary = self.read("summary")
        self.assertIn("Changes: 1 resources, 1 outputs", summary)
        self.assertIn("- create: terraform_data.thing", summary)
        self.assertNotIn(SECRET, summary)
        self.assertIn(SECRET, self.read("store", "plans", "7", "1", sha + ".txt"))
        self.assertEqual(self.state(), "")
        status, output = self.apply(sha)
        self.assertEqual(status, 0, output)
        self.assertNotIn(SECRET, output + self.read("summary"))
        kept = re.search(r"plans/(7/\S+) in shopstate\n\Z", self.read("summary")).group(1)
        self.assertIn(SECRET, self.read("store", "plans", kept))
        self.assertIn(SECRET, self.state())

    def test_another_or_a_changed_plan_is_refused(self):
        sha = self.plan()
        self.assertNotEqual(self.apply("0" * 64)[0], 0)
        before = len(self.calls())
        self.assertIn("64 characters", self.apply("../" + sha)[1])
        self.assertEqual(len(self.calls()), before)
        with open(os.path.join(self.box, "store", "plans", "7", "1", sha + ".tfplan"), "ab") as handle:
            handle.write(b"x")
        status, output = self.apply(sha)
        self.assertNotEqual(status, 0)
        self.assertIn("not the plan that was read", output)
        self.assertEqual(self.state(), "")

    def test_an_earlier_attempts_plan_is_not_found(self):
        self.assertNotEqual(self.apply(self.plan(), ATTEMPT="2")[0], 0)
        self.assertEqual(self.state(), "")

    def test_a_key_from_the_data_is_not_shown(self):
        self.code('for_each = toset(["Ann \\"x\\"] Example"])')
        self.write("infra/test/main.tf", self.read("repo", "infra", "test", "main.tf").replace("thing.output", 'thing["Ann \\"x\\"] Example"].output'))
        self.plan()
        self.assertIn("- create: terraform_data.thing[...]\n", self.read("summary"))
        self.assertNotIn("Example", self.read("summary"))

    def test_a_plan_works_once(self):
        sha = self.plan()
        self.assertEqual(self.apply(sha)[0], 0)
        status, output = self.apply(sha, GITHUB_RUN_ATTEMPT="2")
        self.assertNotEqual(status, 0)
        self.assertIn("make a new plan", output)

    def test_a_failed_plan_keeps_its_text_out_of_the_log(self):
        self.code('input = "%s"\n  lifecycle {\n    precondition {\n      condition     = local.fine\n      error_message = "%s"\n    }\n  }\n}\nlocals {\n  fine = false' % (SECRET, SECRET))
        status, output = self.run_it("scripts/plan.sh")
        self.assertNotEqual(status, 0)
        self.assertNotIn(SECRET, output)
        self.assertIn(SECRET, self.read("store", "plans", "7", "1", "failed.txt"))


class CheckRun(Starter):
    def check(self, environment="production", starter="boss", tested=1, head="abc", owner="boss", **run):
        good = {"path": ".github/workflows/plan-%s.yml" % environment, "head_branch": "main", "conclusion": "success",
                "head_sha": "abc", "run_attempt": 3, "run_started_at": subprocess.check_output(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"]).decode().strip()}
        good.update(run)
        says = {"git/ref/heads/main": {"object": {"sha": "abc"}}, "actions/runs/7": good,
                "apply-test.yml/runs?head_sha=abc&status=success": {"total_count": tested}}
        return self.run_it("scripts/check_run.sh", ENVIRONMENT=environment, STARTED_BY=starter, OWNER=owner, RUN_ID="7",
                           GITHUB_SHA=head, GITHUB_REPOSITORY="acme/shop", GITHUB_SAYS=json.dumps(says))[0]

    def test_a_good_run_passes(self):
        self.assertEqual(self.check(), 0)
        self.assertEqual(self.read("output"), "attempt=3\n")
        self.assertEqual(self.check("test", starter="other", tested=0, owner=""), 0)

    def test_anything_else_is_refused(self):
        for name, fault in {
            "another person": {"starter": "other"}, "nobody named": {"owner": "", "starter": ""}, "not on test yet": {"tested": 0},
            "main moved": {"head": "old"}, "another commit": {"head_sha": "old"}, "another branch": {"head_branch": "dev"},
            "failed": {"conclusion": "failure"}, "unfinished": {"conclusion": None}, "test's plan": {"path": ".github/workflows/plan-test.yml"},
            "old": {"run_started_at": "2020-01-01T00:00:00Z"},
        }.items():
            with self.subTest(name):
                self.assertNotEqual(self.check(**fault), 0)


class CheckFiles(Starter):
    def test_a_fresh_copy_says_what_to_fill_in(self):
        status, output = self.run_it("scripts/check_files.sh")
        self.assertNotEqual(status, 0)
        for name in (".devtech/cloud.json", "infra/test/terraform.tfvars", "infra/production/terraform.tfvars", "apply-production.yml", "CODEOWNERS"):
            self.assertIn(name, output)

    def test_filled_in_it_passes(self):
        self.fill_in()
        self.assertEqual(self.run_it("scripts/check_files.sh"), (0, "The files agree\n"))

    def test_a_wrong_or_shared_subscription_is_refused(self):
        self.fill_in()
        self.write("infra/test/terraform.tfvars", 'subscription_id = "%s"\n' % LIVE_ID)
        status, output = self.run_it("scripts/check_files.sh")
        self.assertNotEqual(status, 0)
        self.assertIn("another subscription", output)
        self.write(".devtech/cloud.json", self.read("repo", ".devtech", "cloud.json").replace(TEST_ID, LIVE_ID))
        status, output = self.run_it("scripts/check_files.sh")
        self.assertNotEqual(status, 0)
        self.assertIn("share a subscription", output)

    def test_a_missing_environment_or_an_odd_id_is_refused(self):
        self.fill_in()
        whole = self.read("repo", ".devtech", "cloud.json")
        cloud = json.loads(whole)
        cloud["environments"].pop()
        for text, says in ((json.dumps(cloud), "then production"), (whole.replace(TEST_ID, "shop-test"), "is not an ID")):
            self.write(".devtech/cloud.json", text)
            status, output = self.run_it("scripts/check_files.sh")
            self.assertNotEqual(status, 0)
            self.assertIn(says, output)


class Bootstrap(Starter):
    def setUp(self):
        super().setUp()
        self.fill_in()
        self.says = {"oidc/customization/sub": {"use_default": True, "sub_claim_prefix": "repo:acme@1/shop@2"}, "deployment-branch-policies": {"branch_policies": []}}
        self.env["ACCOUNT"] = "|".join((TEST_ID, "shop-test", TENANT))

    def go(self, *more, **env):
        return self.run_it("bootstrap.sh", "test", "--project", "shop", "--repo", "acme/shop", "--alert", "ops@shop.example", *more,
                           GITHUB_SAYS=json.dumps(self.says), **env)

    def changes(self):
        looks = (["account", "show"], ["ad", "signed-in-user"], ["identity", "show"], ["role", "definition", "list"], ["rest", "--method", "get"],
                 ["identity", "federated-credential", "show"], ["storage", "account", "management-policy", "show"])
        return [c for c in self.calls() if not any(c[1:1 + len(look)] == look for look in looks)
                and not (c[:2] == ["gh", "api"] and "--method" not in c)]

    def test_without_go_it_changes_nothing(self):
        status, output = self.go()
        self.assertEqual(status, 0, output)
        self.assertEqual(self.changes(), [])
        self.assertIn("Nothing was changed", output)

    def test_every_azure_command_names_the_subscription(self):
        status, output = self.go("--go")
        self.assertEqual(status, 0, output)
        azure = [c for c in self.changes() if c[0] == "az"]
        self.assertGreater(len(azure), 20)
        for call in azure:
            with self.subTest(" ".join(call[:4])):
                self.assertIn(TEST_ID, " ".join(call))

    def test_the_wrong_subscription_or_tenant_stops_it(self):
        for account in ("|".join((TEST_ID, "someone-else", TENANT)), "|".join((TEST_ID, "shop-test", LIVE_ID))):
            self.assertNotEqual(self.go("--go", ACCOUNT=account)[0], 0)
        self.assertEqual(self.changes(), [])

    def test_the_sign_ins_get_no_more_than_they_need(self):
        self.go("--go")
        value = lambda call, flag: call[call.index(flag) + 1]
        grants = [c for c in self.changes() if c[1:4] == ["role", "assignment", "create"]]
        given = {(value(c, "--assignee-object-id"), value(c, "--role"), value(c, "--scope").split("/")[-1]) for c in grants}
        planner, applier = "shop-test-plan-principalId", "shop-test-apply-principalId"
        store = "Storage Blob Data Contributor"
        self.assertEqual(given, {
            ("me-id", "Storage Blob Data Reader", "tfstate"), ("me-id", "Storage Blob Data Reader", "plans"),
            (planner, store, "tfstate"), (planner, store, "plans"), (planner, "Reader", "shop-test-app"),
            (planner, "shop-test-plan-reads-app-11111111", "shop-test-app"),
            (applier, store, "tfstate"), (applier, store, "plans"), (applier, "Contributor", "shop-test-app"),
        })
        subjects = [value(c, "--subject") for c in self.changes() if "federated-credential" in c]
        self.assertEqual(subjects, ["repo:acme@1/shop@2:environment:test-plan", "repo:acme@1/shop@2:environment:test"])

    def test_the_branch_limit_comes_before_the_trust(self):
        self.go("--go")
        kinds = ["limit" if any("deployment-branch-policies" in a for a in c) else "trust" if "federated-credential" in c else "" for c in self.changes()]
        self.assertEqual([k for k in kinds if k], ["limit", "trust", "limit", "trust"])
        self.says["deployment-branch-policies"] = {"branch_policies": [{"name": "main"}, {"name": "dev"}]}
        self.assertNotEqual(self.go("--go")[0], 0)

    def test_the_store_can_be_got_back(self):
        self.go("--go")
        text = "\n".join(" ".join(c) for c in self.changes())
        for part in ("--allow-shared-key-access false", "--allow-blob-public-access false", "--enable-versioning true",
                     "--enable-delete-retention true", "--enable-container-delete-retention true", "--lock-type CanNotDelete"):
            self.assertIn(part, text)

    def test_a_budget_that_is_there_is_left_alone(self):
        self.go("--go")
        self.go("--go", HAS_BUDGET="1")
        self.assertEqual(sum(c[1:4] == ["rest", "--method", "put"] for c in self.changes()), 1)

    def test_a_new_subscription_with_no_budget_yet_gets_the_rest(self):
        status, output = self.go("--go", NEW="1")
        self.assertNotEqual(status, 0)
        self.assertIn("48 hours", output)
        self.assertEqual(sum("federated-credential" in c for c in self.changes()), 2)
        self.assertEqual(self.changes()[-1][:4], ["az", "rest", "--method", "put"])

    def test_a_subject_of_the_repositorys_own_making_stops_it(self):
        self.says["oidc/customization/sub"]["use_default"] = False
        self.assertNotEqual(self.go("--go")[0], 0)
        self.assertEqual(self.changes(), [])

    def test_it_does_not_hand_an_environment_to_another_repository(self):
        self.assertNotEqual(self.go("--go", TRUSTED="repo:other@9/shop@9:environment:test-plan")[0], 0)
        self.assertEqual(self.changes(), [])

    def test_what_is_there_is_looked_at_and_left(self):
        action = "Microsoft.App/containerApps/listSecrets/action"
        self.assertEqual(self.go("--go", ROLE_ALLOWS=action, HAS_RULES="x", HAS_BUDGET="1")[0], 0)
        made = [c[1:4] for c in self.changes()]
        self.assertNotIn(["role", "definition", "create"], made)
        self.assertNotIn(["storage", "account", "management-policy"], made)
        self.assertNotEqual(self.go("--go", ROLE_ALLOWS="*")[0], 0)

    def test_an_unclear_answer_about_the_budget_does_not_replace_it(self):
        self.assertNotEqual(self.go("--go", BUDGET_SAYS="Bad Gateway")[0], 0)
        self.assertFalse([c for c in self.changes() if c[1:4] == ["rest", "--method", "put"]])

    def test_odd_input_is_refused(self):
        for more in (["--project", "Shop!"], ["--repo", "shop"], ["--alert", "nobody"], ["--other"]):
            self.assertNotEqual(self.go(*more)[0], 0)
        self.assertNotEqual(self.run_it("bootstrap.sh", "staging", "--project", "shop", "--repo", "a/b", "--alert", "a@b.example")[0], 0)
        self.assertEqual(self.calls(), [])


class Workflows(unittest.TestCase):
    def setUp(self):
        self.files = {}
        for path in glob.glob(os.path.join(STARTER, ".github", "workflows", "*.yml")):
            with open(path, encoding="utf-8") as handle:
                self.files[os.path.basename(path)] = handle.read()
        self.assertEqual(len(self.files), 7)

    def test_a_pull_request_never_signs_in(self):
        for name, text in self.files.items():
            if "pull_request" in text:
                self.assertEqual(name, "checks.yml")
                for word in ("id-token", "azure/login", "environment:", "secrets.", "vars."):
                    self.assertNotIn(word, text)

    def test_actions_are_pinned_to_commits(self):
        for name, text in self.files.items():
            for action in re.findall(r"uses: (?!\./)(\S+)", text):
                self.assertRegex(action, r"@[0-9a-f]{40}$", name)

    def test_nothing_stored_and_nothing_automatic_in_production(self):
        for name, text in self.files.items():
            self.assertNotIn("secrets.", text, name)
            self.assertNotIn("auto-approve", text, name)
        self.assertRegex(self.files["apply-production.yml"], r"on:\n  workflow_dispatch:\n")
        self.assertNotRegex(self.files["apply-production.yml"], r"\n  (push|schedule|workflow_run):")
        self.assertRegex(self.files["apply-production.yml"], r"\n      owner: \S")


if __name__ == "__main__":
    unittest.main()
