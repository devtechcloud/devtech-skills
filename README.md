# devtech-skills

Skills for [Claude Code](https://claude.com/claude-code) that help you put software live without guessing: your own cloud, a second AI to check the first, what to test, and the facts before you release. One more, `council`, is for the business decisions around it.

They are for people who build with an AI agent and are responsible for what goes live. The agent prepares, checks and explains. You sign up, pay, release and delete.

Use them in this order. You can also use any one on its own.

| When | Skill | Ask Claude something like | What you get |
|---|---|---|---|
| 1. Once, at the start | [`infra`](plugins/devtech/skills/infra/SKILL.md) | "Set up hosting for this project" or "Is this Terraform plan safe to apply?" | An Azure setup in an account you own, with test and production apart, budget alerts and a pipeline. Comes with a [starter](plugins/devtech/skills/infra/starter/README.md) |
| 2. Before you merge a change | [`second-review`](plugins/devtech/skills/second-review/SKILL.md) | "Get Codex to review this before we merge" | A review by a different AI, which can only read. Every finding is kept with its answer, and you see what is still open |
| 3. When the review is settled | [`release-impact-walks`](plugins/devtech/skills/release-impact-walks/SKILL.md) | "What do we need to test for this change?" | The journeys to test, worked out from the files that changed. If it cannot tell, it says to test everything |
| 4. Before you merge, and again before you release | [`release-facts`](plugins/devtech/skills/release-facts/SKILL.md) | "What stands against merging #12?" | What is known, what is missing and what stands in the way. Never "ready" |

The review comes before the testing because fixing what it finds changes the code, and a test counts only for the code it was run on. Steps 2 to 4 repeat for each change.

**At any time:** [`council`](plugins/devtech/skills/council/SKILL.md) gives one verdict on a hard business decision, from separate advisers, each asked on its own. It runs only when you type it, such as `/devtech:council Should we open a second site?`

## Install

In Claude Code:

```
/plugin marketplace add devtechcloud/devtech-skills
/plugin install devtech@devtech-skills
```

Then ask in your own words, or name a skill: `/devtech:infra`.

To remove it: `/plugin uninstall devtech@devtech-skills`.

## What it looks like

`release-facts`, on a pull request of this repository:

```
FACTS ONLY, NOT A VERDICT. ...
  "Skill tests": passed (run 52070495293 attempt 1)
AGAINST MERGING: it is a draft
This tool does not see: reviews, the owner's yes, or if an evidence file is true
```

`infra`, asked to put a gym's booking tool online, does not reach for a hosting company first. It works out what your own Azure account would cost at today's prices, shows that beside the managed platform's price, says which it would pick and why, and leaves the choice to you. Your own cloud is not always the cheaper one, and it says so.

## What you need

| Skill | Needs |
|---|---|
| `infra` | For advice, nothing. To make things: an Azure account, the Azure CLI (`az`), `gh`, `jq` and Terraform |
| `second-review` | Git 2.41 or later, Python 3.9 or later, and Codex and Claude Code on the command line, signed in |
| `release-impact-walks` | Git and Python 3.9 or later |
| `release-facts` | Git, Python 3.9 or later and the GitHub CLI (`gh`), signed in |
| `council` | Nothing more. Codex, signed in, if you want another company's AI on it |

## What the skills will and will not do

- `release-facts` and `release-impact-walks` only read. They do not merge, release or change settings.
- `second-review` sends the project's committed code to the company behind the reviewing AI: OpenAI for Codex, Anthropic for Claude. It lists what would go first, and sends nothing until it is given `--go`.
- `council` gives advice and saves notes. It starts several agents, so it uses more of your Claude allowance than one answer. It asks before a brief goes to another company's AI.
- `infra` shows each command, and what it costs, before it runs. The starter's setup script changes nothing until it is given `--go`.
- Making things in Azure costs money, and an Azure budget sends alerts without stopping the spending.
- A skill is a set of instructions to an AI agent, and an agent can get things wrong. Read a plan before you apply it. Where a rule must hold, such as who may release, enforce it in GitHub and Azure as the pages describe.

## How far along it is

Early. The skills work and are tested, and may still change.

- No automated test runs `council` from start to finish. It has been tried by hand on three made-up businesses.
- The starter has been tested against stand-ins for Azure and GitHub, not yet on a real Azure subscription.
- Azure only, and GitHub only.

## Help

Something wrong or unclear? [Open an issue](https://github.com/devtechcloud/devtech-skills/issues) with what you asked, what happened and what you expected. Leave out passwords, keys, subscription IDs and anything about your customers.

## Working on it

Each skill is a folder in `plugins/devtech/skills/`. Those with scripts have their own tests:

```
python3 scripts/run_tests.py
python3 -m unittest discover -s tests
```

The first runs every skill's tests, the second checks the test runner and the text of the skills. The starter's tests also need `jq` and Terraform, and are skipped without them. GitHub Actions runs everything on each pull request and on `main`, and installs the plugin on a clean machine.

## Licence

[MIT](LICENSE). Use it, change it and share it, and keep the notice.

Made by [Devtech Cloud](https://devtechcloud.com/?utm_source=github&utm_medium=referral&utm_campaign=skills-launch&utm_content=readme). We help teams [build with AI agents safely](https://devtechcloud.com/agentic-engineering/?utm_source=github&utm_medium=referral&utm_campaign=skills-launch&utm_content=readme).
