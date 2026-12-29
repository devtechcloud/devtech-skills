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

Read what the owner has: their files, prices, website and records. Ask only for what you cannot find and the decision turns on. Where two sources disagree, use the newer and say so.

Choose a folder that lasts, outside any repository, such as `~/council/2027-01-15-second-site`. Tell the owner where it is. Save two files there:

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
| Turnover, profit, pay, cash and debts | A ratio: "the fit-out costs about two years' profit" |

Search the brief for each of those before step 2.

## 2. Ask the advisers, all at once

| Seat | Judges |
|---|---|
| Customer, one for each market in question | What they would do and pay, and what makes them say no |
| Money | Price, cash, and what it costs if it fails |
| Delivery | Hours, people, and what breaks when it grows |
| Outsider, a different company's AI | The whole decision, and what the question gets wrong |

Swap a seat when the decision needs another, such as a landlord or a lender. Always keep a customer. Give the first three to separate agents, each with the brief's path, its seat and this:

> Read only the brief. Answer each numbered question from your seat, with a position and a number where one applies. Then give the strongest reason you could be wrong, and the cheapest test that would show it. Mark anything not in the brief as your assumption. 300 words at most.

**The outsider needs the owner's yes.** Show them the brief, name the company it goes to, and wait. With Codex installed and signed in, put the same instruction and the brief in `ask.md`, then run it from a new empty folder:

```sh
codex exec --sandbox read-only --skip-git-repo-check -C "$EMPTY" -o "$FOLDER/outsider.md" - < "$FOLDER/ask.md"
```

Without a yes, or without another AI, leave the seat empty and say so in the verdict. Do not fill it with another Claude.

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
- It does not send, spend, publish or change a price. The owner does.
