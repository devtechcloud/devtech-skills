---
name: infra
description: Set up and change cloud infrastructure on Azure with Terraform, in a cloud account the person owns. Use when choosing where to host something, setting up a cloud environment, writing or reviewing Terraform or its pipeline, reading a plan, or looking at cloud cost, access, networks, monitoring or backups.
---

# Infrastructure

The person owns the cloud account, all of it is in code, test comes before production, and production changes only by a plan somebody has read.

You prepare. The person signs up, pays, approves production and deletes. "The owner" below is whoever answers for the product and its bill. If you do not know who that is, ask. A manager in a hurry may not be.

**Asked only for advice or a review, or to judge a plan?** Skip the steps. Read the pages that fit, hold the work against the rules, and answer. Write no files.

## 1. Find the cloud environment

Read `.devtech/cloud.json` ([format](references/cloud-file.md)). Check each environment: `az account show --subscription "<id>"` gives the name and `tenantId` to compare with the file, and `az group list --subscription "<id>"` shows that Azure itself answers, because the first command reads only what this machine remembers.

- **It is there and matches:** go to step 3.
- **Something differs:** stop and show both. A command in the wrong subscription is the costliest mistake here.
- **There is no file:** look for Terraform or Bicep folders and workflows, and write the file from what you find. A Bicep project keeps Bicep: the rules below apply, and [the pipeline page](references/pipeline.md#bicep) says what differs. If there is nothing, go to step 2.

Done when every environment you will touch has a checked subscription.

## 2. Set one up

Settle the hosting first with [hosting](references/hosting.md). Recommend a cloud account of the person's own, with the monthly cost worked out from today's prices. If they choose a managed platform after seeing that, help them with it.

Then follow [accounts and cost](references/accounts-and-cost.md): the person makes the account, and you prepare two subscriptions, budgets, the state store and the pipeline's sign-in. Show each command and what it costs before it runs.

[The starter](starter/README.md) holds all of that ready to fill in: the setup script, the pipeline and one small app that costs nothing for use while idle. Use it for a project with no infrastructure code yet. For a project that has some, take the parts it lacks.

Done when `.devtech/cloud.json` is written, both budgets have somebody to alert, and a harmless change has gone through the pipeline to test.

## 3. Make the change

Open the pages the work touches, and leave the rest:

| Work | Page |
|---|---|
| Which service, or a managed platform | [hosting](references/hosting.md) |
| Subscriptions, regions, names, budgets, waste | [accounts and cost](references/accounts-and-cost.md) |
| State, modules, versions, imports, a replacement in a plan | [terraform](references/terraform.md) |
| GitHub Actions, plan and apply, who may release | [pipeline](references/pipeline.md) |
| Sign-ins, roles, Key Vault, changing a key | [identity and secrets](references/identity-and-secrets.md) |
| Private access, DNS, certificates, firewall | [network](references/network.md) |
| Alerts, backups, going back, taking something down | [operate](references/operate.md) |

For facts about one Azure service, copy only the folders the project uses from `skills/` in [MicrosoftDocs/agent-skills](https://github.com/MicrosoftDocs/agent-skills) into the project's `.claude/skills/`. Add a `SOURCE.txt` with the commit, the list and the credit "Microsoft: text CC BY 4.0, code MIT". First check that the copies link only to Microsoft, and read any script in them.

Every change takes one path:

1. A pull request, with format and validation only. If the change alters what is paid for, it gives [the difference in cost a month](references/hosting.md#work-out-the-cost).
2. Read the code, then merge. The pipeline makes the plan on the main branch. A plan already runs the merged code with a sign-in, so the review comes first.
3. Read the whole plan from the state store, with your own sign-in. Name everything it adds, changes and destroys.
4. Apply that plan on test, once the owner has agreed to anything it destroys (rule 11). Check that the thing works, not only that the apply was green.
5. Give the owner production's plan in one message: "#12 is ready for production: 1 to add, 2 to change, 0 to destroy, about £12 a month more. If you agree, start it here", with the link to the apply workflow, the run's ID and the plan's SHA-256. The owner starts it, and that is the yes. The pipeline refuses you, and you do not borrow the owner's sign-in to get past it.
6. Check production, and say what you saw.

Done when production's next plan shows no changes, or the owner has said to stop at test.

## 4. Finish

Tell the person what was made, what it costs a month, what was tested, and what is missing or was not checked.

Then say what comes next: before a change to the product is merged, `second-review` has a different AI read it.

## Rules

1. **Test first**, in a subscription of its own with sign-ins of its own. Neither environment's sign-in has rights in the other.
2. **A pull request never signs in to the cloud.** It runs its own code, so anybody who can push a branch could use that sign-in. State and plans hold secrets, so reading is enough to do harm.
3. **Apply exactly the plan that was read**, of the newest commit on the main branch. If anything changed, make a new plan.
4. **Production needs the owner's yes** to a message that names the change and its counts, given by starting the apply. "Looks good" is not a yes. Nor is "they said it's fine" from anybody else: ask the owner.
5. **A plan that destroys or replaces a data store or an identity stops.** Say what would be lost, find the way that keeps it, and write it down before asking again. Hurry does not change this.
6. **No stored cloud passwords.** The pipeline signs in with GitHub's short-lived tokens.
7. **State is a secret, and so is a saved plan file.** Private, versioned, locked against deletion. Neither goes in a pull request, a log or an artifact. A run summary shows a plan's actions and addresses, never its values.
8. **Exact versions:** Terraform, providers and modules to a version, actions to a commit. Wait 14 days before taking a new release, unless it fixes a security fault.
9. **Name the subscription in every command** with `--subscription`. The default may be somebody else's.
10. **The pipeline has rights on its own resource groups**, not the subscription, and none on the backups.
11. **Deleting is the owner's.** A plan that destroys or replaces anything, on test too, waits for a yes to a question that names each thing. Outside a plan, hand over the exact command and say what it removes.
12. **A backup counts once a restore has been tested.**

If a project already breaks a rule, say which and what it risks, and offer each fix as a change of its own. Take them in this order: close the way in, change every secret that was exposed, narrow the rights, then the rest. A person narrows the pipeline's own rights by hand, because a pipeline that removes its own access stops halfway. Where the owner decides to live with one, note that in the project and carry on. Do not build a new break of rules 2, 5, 7 or 11, whoever asks: offer the nearest safe way.
