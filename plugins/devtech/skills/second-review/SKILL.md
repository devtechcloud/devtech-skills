---
name: second-review
description: Have a different AI review a change before it is merged, and keep every finding with its answer. Use when asked for a second opinion, a code review by another AI, Codex checking Claude's work or Claude checking Codex's, or before merging code that an AI wrote. Shows what is open and never merges.
---

# Second review

Whoever writes a change does not mark it, and that goes for an AI too. One script gives a second AI a copy of the change that it can only read, keeps each finding in a file, and shows what is still open. You answer the findings. The owner decides about the merge.

## Before the first run

1. Work in a full clone, with Git 2.41 and Python 3.9 or later. Both AIs run from the command line: `codex` and `claude`, each installed and signed in.
2. **Pick the reviewer:** `codex` for what Claude wrote, `claude` for what Codex wrote. With only one of them here, use it for both. That is a fresh pair of eyes but a weaker check, so say so to the owner.
3. **Get the owner's yes to the reviewer.** The project's committed code goes to the company behind it: OpenAI for `codex`, Anthropic for `claude`. An owner who asked for that reviewer by name has said yes.
4. Choose a folder for this change's records, outside the repository and somewhere that lasts, such as `~/reviews/shop-12`. One folder for each change.
5. Set `SKILL_DIR` to the absolute path of this skill.

## Review a change

1. **Commit first.** The review is of one commit, so work that is not committed is not reviewed. Run the project's own tests.
2. **Look at what would go.** Without `--go`, nothing is sent:

   ```sh
   python3 "$SKILL_DIR/scripts/second_review.py" review main "$COMMIT" "$FOLDER" --writer claude --reviewer codex
   ```

   Give the full 40-character commit, and the branch the change goes into in place of `main`. Open every file on a `LOOK YOURSELF` line. If one holds a real password, key or somebody's data, stop and tell the owner: it is already in the project's history.
3. **Send it:** the same command with `--go`. It can take 20 minutes, so run it in the background. `NOT REVIEWED` means exactly that, whatever else it printed.
4. **Answer every finding** in the record it names. Check each against the code yourself first, because a reviewer can be wrong. Fill in three fields:

   | `answer` | When | Also fill in |
   |---|---|---|
   | `fixed` | You changed the code, with a test that failed before | `commit`: the full commit of the fix |
   | `not_a_fault` | The code is right | `why`: what in the code shows it |
   | `left` | Real, but not now, or not yours to decide | `why`: what the owner needs to know |

   Fix the fault that was found and no more. A redesign, or a choice about money or customers, is `left`.
5. **Have the fixes reviewed.** They are new code. Run it again with the commit you last had reviewed in place of `main`, and the new commit. The reviewer sees your answers and checks the fixes.
6. **Stop after three reviews** of one change. Mark what remains `left` and take it to the owner.

## Tell the owner

```sh
python3 "$SKILL_DIR/scripts/second_review.py" status main "$COMMIT" "$FOLDER"
```

Run it on the newest commit. Then tell the owner, in this order:

1. Every `NOT REVIEWED`, `OPEN`, `COULD NOT BE READ` and `LOOK YOURSELF` line.
2. Every `FOR THE OWNER` line, as a question they can answer.
3. How many were fixed, and each one you called not a fault, with your reason.
4. The question: do they want it merged?

**The owner merges, or says yes to this commit after reading that.** "Merge it if the review is good", said beforehand, is not that yes, because nobody had seen the findings.

**What comes next:** with the findings settled, `release-impact-walks` works out what to test on this commit, and `release-facts` shows what else blocks the pull request. A fix made after testing is a new commit, so review it and test again.

## What it cannot do

- It cannot tell if a fix works or a reason holds. The second AI can miss things too, so keep your tests and the people who read the code.
- The commands `codex` runs can read the copy and the computer's own system files, and nothing else of yours. They cannot write, reach the network or see the passwords and tokens in your environment variables, and Codex gets none of the apps connected to your account. It needs a recent Codex, tested with 0.180.0: an older one that does not know these rules stops, and nothing is reviewed.
- Codex also sends your own standing instructions, from `AGENTS.override.md` or else `AGENTS.md` in `~/.codex` (or `$CODEX_HOME`). On a computer an employer manages, their settings can loosen these limits.
- It does not see submodules or the contents of large files kept in Git LFS.
- Anyone who can edit a record can change what it says. Where a review must happen, make it a required check or a required review in GitHub.
- It does not merge, push, comment or approve.

## Verify the skill

Run `python3 -m unittest discover -s tests` from the skill folder. The tests are offline, with stand-ins for both AIs.
