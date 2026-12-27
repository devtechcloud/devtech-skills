# The pipeline

## The shape

| When | Job | Cloud sign-in |
|---|---|---|
| Pull request | `fmt -check`, `init -backend=false`, `validate`, offline checks | None |
| Push to main, or started by hand on main | Plan, save the plan and its full text in the state store, show the actions and the plan's SHA-256 in the run summary | That environment's planning identity |
| Started by hand on main, with the run's ID and the SHA-256 of the plan that was read | Apply that saved plan | That environment's applying identity |

[The starter](../starter/README.md) has all of this as files. What follows says why it is so, for changing it or for a project with a pipeline of its own.

Give each environment its own plan workflow and apply workflow (`plan-test.yml`, `apply-test.yml` and so on), calling shared steps. Then a fault in production's plan does not hold up test.

## The apply job

It refuses unless the run was its own environment's plan workflow, ran on main, succeeded, is of main's newest commit and is under a day old. Then it downloads that run's plan, compares its SHA-256 with the one given, and applies it. The SHA-256 matters: starting a run again keeps its ID and can put another plan under it. Terraform refuses a plan when the state has changed since, but it does not notice a change made by hand in Azure. After one of those, plan again. A new plan needs a new yes.

```yaml
- name: Check the plan run
  env:
    GH_TOKEN: ${{ github.token }}
    RUN_ID: ${{ inputs.run_id }}
  run: |
    [[ "$RUN_ID" =~ ^[0-9]+$ ]] || exit 1
    got=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$RUN_ID" \
      --jq '[.path, .head_branch, .conclusion, .head_sha, (now - (.run_started_at | fromdate) < 86400)] | join(" ")')
    newest=$(gh api "repos/$GITHUB_REPOSITORY/git/ref/heads/main" --jq .object.sha)
    [ "$got" = ".github/workflows/plan-production.yml main success $newest true" ] || { echo "::error::Not a good, recent plan of main's newest commit"; exit 1; }
```

Production's job has one more step. It refuses anybody but the owner, and a commit that has not been applied on test:

```yaml
- name: Check the owner started it and test came first
  env:
    GH_TOKEN: ${{ github.token }}
    STARTED_BY: ${{ github.triggering_actor }}
    OWNER: the-owners-github-name
  run: |
    [ "$STARTED_BY" = "$OWNER" ] || { echo "::error::Only $OWNER applies to production"; exit 1; }
    tested=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/apply-test.yml/runs?head_sha=$GITHUB_SHA&status=success" --jq .total_count)
    [ "$tested" -gt 0 ] || { echo "::error::This commit has not been applied on test"; exit 1; }
```

- One apply at a time for each environment: a `concurrency` group for its applies only, with `cancel-in-progress: false`. That protects a running apply. [A waiting one is still dropped when another joins](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#concurrency), so check that yours ran. Plans stay out of the group and wait for the state's lock instead.
- Give `id-token: write` to the plan and apply jobs only. The apply jobs also need `actions: read` to look up runs. Leave everything else at `contents: read`.
- What `terraform apply` prints can hold values too, such as outputs. Send it to a file and keep that beside the plan.
- Pin each action to a full commit, with the version in a comment.

## The plan job

Everybody who can read the repository can read its logs and summaries, and `sensitive` hides only what somebody marked. So send the plan's text to a file, and show only what happens to what. Set `shell: bash` on the step, so that a failure inside a pipe stops it.

```sh
terraform plan -input=false -lock-timeout=10m -out=tfplan > plan.txt 2>&1 || { echo "::error::The plan failed: read plan.txt in the state store"; exit 1; }
terraform show -json tfplan > plan.json
{
  sha256sum tfplan
  jq -r '
    [.resource_changes[]? | select(.change.actions != ["no-op"] or .previous_address or .change.importing)] as $r
    | [.output_changes // {} | to_entries[] | select(.value.actions != ["no-op"])] as $o
    | "Changes: \($r | length) resources, \($o | length) outputs",
      ($r[] | (.change.actions | join(" and "))
        + (if .change.importing then ", import" else "" end)
        + (if .previous_address then ", moved from " + .previous_address else "" end)
        + ": " + .address),
      ($o[] | "output: " + .key)' plan.json
} >> "$GITHUB_STEP_SUMMARY"
```

The key in an address, as in `thing["name"]`, comes from your data. Leave it out as well if that could tell somebody something: the starter does.

Upload `plan.txt` with a step that runs even when the plan failed, and leave `plan.json` out.

## "We want the plan in the pull request"

Many teams do that, so say why this one does not. A pull request runs its own copy of the workflow and the Terraform code. To plan, it needs a sign-in that can read state, and state holds secrets. Anybody who can push a branch, or a bot that updates a dependency, then has them.

What to offer: the plan on main is still read before anything is applied, and a wrong one is reverted. Somebody who needs a plan earlier can run it on their own machine with their own sign-in, on code they have read, with `-lock=false` so that reading the state is enough.

A sign-in that can read only test is not a safe middle way: test's state holds passwords too, and what a pull request can run there it can also change or send out.

## Where the saved plan goes

In the environment's state store, beside the state it was made from, as `plans/<run ID>/<attempt>/<SHA-256>.tfplan`. The apply job takes the last attempt's, and a second attempt cannot replace the first. The owner, and whoever reads plans, needs [Storage Blob Data Reader](https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles/storage) on the container: being Owner of the subscription does not let you read a blob with your own sign-in. The `ARM_*` settings sign in Terraform only, so the job signs in the Azure CLI as well, with `azure/login`, the same IDs and the subscription's, and copies the file with `az storage blob upload --auth-mode login`. A GitHub artifact can be downloaded by anybody who can read the repository. Delete plans after a week with a storage lifecycle rule on their folder. The rule must cover old versions too, because versioning keeps a deleted plan and the secrets in it. Soft delete then holds it for its own number of days more.

## Sign-in without a stored password

Make two identities for each environment, one that plans and one that applies, each with a federated credential for GitHub, and set `ARM_USE_OIDC=true`, `ARM_USE_AZUREAD=true`, `ARM_CLIENT_ID` and `ARM_TENANT_ID`. The IDs are not secrets.

Two, because a plan is not harmless: it runs providers and data sources, and those can run code. With one identity, a merged change could alter production before the owner is asked. The planning identity can read the resources, and write only in the state store, for the lock and the saved plan. 
**Reading an app can mean reading its secrets.** To plan a Container App, the provider lists the app's secrets. For a function app it lists the settings, connection strings and publishing sign-in. The Reader role does not allow that, so the first plan after the app exists fails with 403. Give the planning identity a custom role with only the list actions the error names, on that app's resource group. Then make it worth little: keep the secrets in Key Vault and let the app refer to them, and turn off basic publishing sign-in on function apps, because that one can deploy code.

Azure trusts one exact subject. Choose it with care:

- **Use** a GitHub environment for each identity, such as `production-plan` and `production`, limited to the main branch. Test's jobs then cannot ask for production's sign-in. [Private repositories need GitHub Pro or Team for the branch limit](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).
- **Not the main branch by itself.** Any job on main could then ask for any of these sign-ins, test's job for production's too. Where the plan has no environments, stop and tell the owner: pay for the GitHub plan that has them, or keep production's pipeline in a repository of its own.
- **Never** `pull_request`.

[Repositories made, renamed or moved after 15 July 2026 have the owner's and repository's IDs in the subject](https://docs.github.com/en/actions/reference/security/oidc). Ask GitHub for the exact start of it, and add `:environment:<name>`:

```sh
gh api repos/<owner>/<repository>/actions/oidc/customization/sub --jq .sub_claim_prefix
```

When it does not match, Azure's error names the subject it was given.

## Who may release

A pipeline is as safe as the rules on its branch. Protect main: changes by pull request, required checks, no force push. Protect release tags in the same way if a tag deploys.

[Required reviewers on an environment work only in public repositories on the Free, Pro and Team plans](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments). Where you have them, use them. Without them, anybody with write access can start the apply, so the job itself checks who started it, as above. That check is as good as the review of changes to the workflow, and it cannot tell the owner from an agent that uses the owner's GitHub sign-in. Give agents an account of their own without admin rights.

## Your own runners

A runner inside a private network can reach what GitHub's cannot. Keep pull requests off it: [code from one can take over the machine](https://docs.github.com/en/actions/reference/security/secure-use), and stay there for the next deployment. A label is no protection, because a pull request can change its own workflow to ask for it. Start a fresh runner for each plan or apply, and remove it afterwards.

## Bicep

`az deployment group what-if` takes the place of the plan, with one difference: [Azure keeps no saved plan to apply](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/validation-deployment-gates). So:

1. On main, run what-if and keep its text where a plan would go. It can hold secrets too.
2. Read it. [Some of what it lists will not happen, and some it cannot work out](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if). Look into every `Delete`, and every `Ignore` on something the file mentions.
3. Deploy the same commit, parameters and Bicep version. Run what-if again first, and stop if it differs from the one that was read.

Deploy in incremental mode, the default. Complete mode deletes whatever the file does not mention.

## New versions

Let Dependabot propose them. Its [`cooldown`](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference) sets the wait for version updates, and Terraform accepts `default-days`. Check the release date yourself before merging: with a loose version range, the lock file can take a newer release than the pull request names. Dependabot does not watch the Terraform version in your workflow, so look at that once a month.
