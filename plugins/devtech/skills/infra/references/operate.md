# Running it

## Know when it breaks

Before real users arrive, have these, each with a person who gets the alert:

1. A check from outside that the product answers, on a page that touches the database.
2. The rate of failed requests, and slow ones.
3. The database near its limits, and full disks.
4. Scheduled work that did not run. Silence looks like success, so alert on the absence.
5. Certificates and secrets about to expire.
6. The budget.

Each alert names what to do first. Set one off on purpose to prove that it arrives. Remove an alert that nobody acts on.

Give each app a health address that says which build and environment it is. The `release-facts` skill reads it.

Set a daily cap and a retention period on logs, and alert when the cap is reached, because logging then stops. Keep personal data and secrets out of logs.

## Backups

Ask two questions and write down the answers: how much work may be lost, and how long may it be down?

- Turn on point-in-time restore for the database, with a retention that fits.
- Versioning and soft delete protect files from a mistake. They do not protect from somebody who controls the account.
- So keep one copy where neither the app nor the pipeline can delete it: another resource group, or another subscription.
- Test a restore into a new place, count the rows, and time it. Do it once before launch and then on a schedule. Until then, say "backups are on, no restore tested".

## Going back

- An app: deploy the previous build. Keep it ready.
- Infrastructure: revert the pull request, read the new plan, apply it. A revert can destroy things too.
- Data: a changed schema does not go back with the code. Make database changes that the previous build can still work with.

Write the steps down before the release.

## When something is wrong now

Tell the owner first. Stop the harm with the smallest step that can be undone, such as switching a feature off or going back a build. Save the logs. Find the cause afterwards. If something was fixed by hand, bring the code level the same day, or the next apply undoes the fix.

## Taking something down

1. List what is there, what uses it and the data it holds.
2. Take a last copy of the data, and say how long it is kept.
3. Stop it for a week or two before deleting. Some start again by themselves: a stopped PostgreSQL server does after seven days.
4. Remove its DNS records first. [A record left pointing at a deleted service](https://learn.microsoft.com/en-us/azure/security/fundamentals/subdomain-takeover) lets a stranger take the name.
5. Give the person the exact command, with the list of what it removes.
6. Remove the role assignments, federated credentials, repository settings and alerts it leaves behind.
