#!/usr/bin/env bash
# Refuse to apply unless the plan is a good, recent one of main's newest commit.
# Production also needs its owner to start it, after test.
set -euo pipefail
stop() { echo "::error::$1"; exit 1; }
api() { gh api "repos/$GITHUB_REPOSITORY/$1" --jq "$2"; }

[[ "$RUN_ID" =~ ^[0-9]+$ ]] || stop "The run ID is a number"
newest=$(api git/ref/heads/main .object.sha)
[ "$GITHUB_SHA" = "$newest" ] || stop "Main has moved on. Make a new plan"
got=$(api "actions/runs/$RUN_ID" '[.path, .head_branch, .conclusion, .head_sha, (now - (.run_started_at | fromdate) < 86400)] | join(" ")')
[ "$got" = ".github/workflows/plan-$ENVIRONMENT.yml main success $newest true" ] ||
  stop "Run $RUN_ID is not a good plan of $ENVIRONMENT, for main's newest commit, from the last day"

if [ "$ENVIRONMENT" = production ]; then
  [ -n "$OWNER" ] || stop "apply-production.yml names no owner"
  [ "$STARTED_BY" = "$OWNER" ] || stop "Only $OWNER applies to production"
  tested=$(api "actions/workflows/apply-test.yml/runs?head_sha=$newest&status=success" .total_count)
  [ "$tested" -gt 0 ] || stop "This commit has not been applied on test"
fi
# Started again, a run keeps its ID. Only its last attempt's plan is good.
echo "attempt=$(api "actions/runs/$RUN_ID" .run_attempt)" >> "$GITHUB_OUTPUT"
echo "Checked: the plan is recent, good and of main's newest commit"
