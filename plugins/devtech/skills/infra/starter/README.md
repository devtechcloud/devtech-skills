# The starter

A test environment and a production environment on Azure, with the pipeline that changes them and one small web app to prove that it all works. The app is Microsoft's sample page. Put your own in its place later.

**How far it is tested:** the scripts run against stand-ins for Azure and GitHub, with the real Terraform, and the app's module runs against Terraform's stand-in for Azure. It has not been run on a real subscription. Go through test first, and expect that something may need a fix.

## What is in it

| File | What it does |
|---|---|
| `.devtech/cloud.json` | Which subscription each environment is |
| `infra/bootstrap.sh` | Prepares one environment, once: state store, two sign-ins with no password, budget alerts, GitHub's environments |
| `infra/test`, `infra/production` | What each environment has |
| `infra/modules/app` | The app, the same in both |
| `infra/scripts` | What the pipeline runs |
| `.github/workflows` | Checks on a pull request, a plan after each merge, an apply by hand |

It makes, for each environment, two resource groups, a storage account, two identities and a container app with its environment. The app stops when nobody uses it and has a limit on copies. Work out the month's cost with [the hosting page](../references/hosting.md#work-out-the-cost) before you begin.

## Before you begin

- Two Azure subscriptions, and somebody who is Owner of both.
- A GitHub repository with no `infra` or `.devtech/cloud.json` of its own yet. If it is private, it needs GitHub Pro or Team, because the free plan has no environments there.
- Admin rights on that repository.
- `az`, `gh`, `jq` and Terraform 1.16.4 on the Owner's machine, signed in to Azure and GitHub.

## Steps

1. **Copy** everything in this folder except this file into the repository, on a branch. Bring the hidden folders too. If a file of that name exists, join them by hand.
2. **Fill in every `CHANGE-ME`**: `.devtech/cloud.json` ([format](../references/cloud-file.md)), the two `terraform.tfvars` files, and the owner's GitHub name in `apply-production.yml` and `CODEOWNERS`. `infra/scripts/check_files.sh` says what is left.
3. **Open a pull request** and wait for its `checks` to pass. Do not merge it yet. Then **protect `main`** in GitHub: changes by pull request only, `checks` required, no force push. If anybody else can write to the repository, a person or an agent, also require one approval and a review from code owners. Without that, somebody could merge a change that lets them start production. In a repository with one writer there is nobody to stop, and nothing does. If your GitHub plan has required reviewers, add the owner to the `production` environment after step 4.
4. **Show the setup** for test, and read what it prints:

   ```sh
   az account set --subscription <test's ID>
   infra/bootstrap.sh test --project shop --repo acme/shop --alert ops@shop.example
   ```

   With the owner's yes, the Owner of the subscription runs it again with `--go`. The same for `production`. Use the same `--project` in both, and in the `terraform.tfvars` files.
5. **Merge the pull request.** "Plan test" and "Plan production" run by themselves.
6. **Read test's plan.** The run summary gives a run ID and a SHA-256. The whole plan is in the state store, at the path the summary names, and whoever ran the setup may read it:

   ```sh
   az storage blob download --auth-mode login --account-name <store> --container-name plans \
     --name <run ID>/<attempt>/<SHA-256>.txt --file plan.txt --subscription <ID>
   ```
7. **Start "Apply test"** by hand with the run ID and the SHA-256. The run summary names a file in the same store that holds the app's address. Open it, and look.
8. **Production** the same way. Only the owner can start it, only after test, and only while the plan is under a day old and of `main`'s newest commit.

Done when both addresses answer and both environments' next plans show no changes.

## When something is refused

| Message | Why |
|---|---|
| The setup stops at the budget | A new subscription can take 48 hours to accept one. The rest is done. Run the setup again before you apply anything |
| "not a good plan of..." | The plan failed, is over a day old, or `main` has moved on. Start the plan again |
| "has not been applied on test" | Do step 7 for this commit first |
| `AADSTS700213` or "no matching federated identity" | GitHub's name for the job and Azure's trust differ, as after a repository was renamed. Run the setup again: it says what Azure trusts now |
| 403 soon after the setup | New roles take some minutes. Make a new plan |
| 403 on `listSecrets` or another `list` action | A new kind of resource needs one more action in the planning role: [why](../references/pipeline.md#sign-in-without-a-stored-password) |
| `ZoneRedundant` or SKU not available | The region has no zones. Change `Standard_ZRS` in `infra/bootstrap.sh` |

## Before real data goes in

Decide the network first, because this app's environment cannot be changed to a private one later: [network](../references/network.md). The starter has no database, no alerts beyond the budget, and keeps no logs from the app: [operate](../references/operate.md).

## Taking it down

Remove the app through a pull request, plan and apply. The state store has a lock and is the owner's to delete, last: [operate](../references/operate.md#taking-something-down).
