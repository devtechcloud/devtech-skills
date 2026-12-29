---
name: council
description: Use when the owner of a business asks for a council, or types /devtech:council, for a decision that is expensive to get wrong, such as a price, an offer, a new market, a second site, a hire or a big job.
disable-model-invocation: true
argument-hint: "[the decision]"
---

# Council

Separate advisers answer the same short brief without seeing each other. You chair, check what they say, and give one verdict. Advisers agreeing is not evidence: they are AIs, and only real customers prove a price or a market.

If one good answer or one fact would settle it, say so and answer it without the council.

## 1. Write the brief

Read what the owner has: their files, prices, website and records. Ask only for what you cannot find and the decision turns on. Where two sources disagree, use the one in force, such as a signed lease over a newer draft, and say so. If it is unclear and matters, ask.

Make a new folder for this run, somewhere that lasts and outside any repository, such as `~/council/2027-01-15-second-site`. If the name is taken, add a number. Tell the owner where it is. Save two files there:

**`before.md`**: your own answer now, in three lines. The council is judged against it.

**`brief.md`**, one page:

- **Decision:** at most three numbered questions, with "neither" allowed.
- **Facts:** each marked agreed, measured, estimated or unknown.
- **Worked example:** the sums for one typical case.
- **Limits:** time, money, law, and what can change.

Every adviser sees the brief, so keep these out of it:

| Leave out | Write instead |
|---|---|
| Names of the business, staff, customers and suppliers | "a dentist", "one customer" |
| Anything told in confidence | The general risk: "test each option against losing one dentist" |
| Turnover, profit, pay, cash and debts | A size in words: "the fit-out is large against a normal year's profit" |

A ratio beside a real amount gives the private figure away: a 120,000 fit-out that costs "two years' profit" says the profit is 60,000. Search the brief for each of these, and for any sum that leads back to one, before step 2.

## 2. Ask the advisers, all at once

| Seat | Judges |
|---|---|
| Customer, one for each market in question | What they would do and pay, and what makes them say no |
| Money | Price, cash, and what it costs if it fails |
| Delivery | Hours, people, and what breaks when it grows |
| Outsider, a different company's AI | The whole decision, and what the question gets wrong |

Swap a seat when the decision needs another, such as a landlord or a lender. Always keep a customer. Start one new agent for each seat except the outsider, so two markets means four agents. Do not use forks: a fork has already read the private records and your own answer. Put the brief itself in each prompt, not its path, with the seat, what that seat judges, and this:

> Use only the brief below, and open no files. Answer each numbered question from your seat, with a position and a number where one applies. Then give the strongest reason you could be wrong, and the cheapest test that would show it. Mark anything not in the brief as your assumption. 300 words at most.

**The outsider needs the owner's yes.** Show them the brief, name the company it goes to, and wait. Codex also sends the owner's own standing instructions, from `AGENTS.override.md` or else `AGENTS.md` in `~/.codex` (or `$CODEX_HOME`). If there are any, show them with the brief, and do not send if they hold anything private. With Codex installed and signed in, write `ask.md`: "You are the outsider. Judge the whole decision, and say what the question itself gets wrong", then the instruction above, then the brief. Run this as one command, with the council's folder filled in:

```sh
(
  set -eu
  FOLDER="/full/path/to/the/council/folder"
  EMPTY="$(mktemp -d)"
  trap 'rmdir "$EMPTY"' EXIT
  rm -f "$FOLDER/outsider.md"
  codex exec --sandbox read-only --ephemeral --ignore-user-config --ignore-rules --skip-git-repo-check \
    --no-read-memories --no-subagents --web-search disabled --strict-config \
    -c project_doc_max_bytes=0 -c 'model_provider="openai"' \
    -c skills.include_instructions=false -c include_environment_context=false \
    --disable shell_tool --disable unified_exec --disable view_image --disable apps --disable plugins \
    --disable hooks --disable browser_use --disable in_app_browser --disable computer_use \
    -C "$EMPTY" -o "$FOLDER/outsider.md" - < "$FOLDER/ask.md"
  test -s "$FOLDER/outsider.md"
)
```

Keep every flag. A read-only sandbox alone still lets Codex read the owner's other files and use the apps connected to their account, such as email. If Codex refuses a flag, it needs updating. On a computer an employer manages, their settings can still send the brief through another company: ask first. The answer counts only if the whole command ends with exit 0.

Without a yes, without another AI, or if the run fails, leave the seat empty and say so in the verdict. Do not fill it with another Claude.

## 3. Give the verdict

1. Redo every sum an adviser relies on.
2. Check the advice against the records they could not see.
3. Before you write "most said" or "all agreed", go back and count who said it.
4. Judge the arguments, not the votes.

Save `verdict.md`, one page, and give the owner the same in plain words:

1. **Decision** for each question, with the number.
2. **Agreed**, and whether that rests on a fact or on shared guesswork.
3. **Clashed**, who was right and why.
4. **What changed** from `before.md`. If nothing did, say so.
5. **Do first:** one step.
6. **Would change this:** the real result that overturns it.

## What it cannot do

- It cannot tell you what customers will do. It gives you a test to find out.
- It is not legal, tax or medical advice. Name the person to ask.
- It sends nothing without a yes. It does not spend, publish or change a price. The owner does.
- The Claude advisers may still see the owner's standing instructions in `CLAUDE.md`. Those stay with Claude. The outsider gets the brief, and the Codex instructions shown with it.
