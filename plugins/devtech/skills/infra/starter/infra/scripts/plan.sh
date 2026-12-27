#!/usr/bin/env bash
# Plan one environment. The plan and its text go to the state store. The run
# summary shows only what happens to what, because anybody who can read the
# repository can read it.
set -euo pipefail
cd "$(dirname "$0")/../$ENVIRONMENT"

here="$GITHUB_RUN_ID/$GITHUB_RUN_ATTEMPT"
keep() {
  az storage blob upload --auth-mode login --account-name "$STATE_ACCOUNT" \
    --container-name plans --name "$here/$1" --file "$2" --only-show-errors --output none
}

# GitHub's sign-in lasts minutes and a plan can wait longer, so get the store's token now.
az account get-access-token --resource https://storage.azure.com/ --output none

terraform init -input=false -lockfile=readonly -backend-config="storage_account_name=$STATE_ACCOUNT"

if ! terraform plan -input=false -no-color -lock-timeout=10m -out=tfplan > plan.txt 2>&1; then
  keep failed.txt plan.txt
  echo "::error::The plan failed. Read plans/$here/failed.txt in $STATE_ACCOUNT"
  exit 1
fi

sha=$(sha256sum tfplan | cut -d ' ' -f 1)
keep "$sha.tfplan" tfplan
keep "$sha.txt" plan.txt

terraform show -json tfplan > plan.json
{
  echo "Plan for $ENVIRONMENT. Run ID: $GITHUB_RUN_ID"
  echo
  echo "SHA-256: $sha"
  echo
  # A key such as thing["name"] can be anything, so it is left out here.
  jq -r '
    def shown: gsub("\\[\"([^\"\\\\]|\\\\.)*\"\\]"; "[...]");
    [.resource_changes[]? | select(.change.actions != ["no-op"] or .previous_address or .change.importing)] as $r
    | [.output_changes // {} | to_entries[] | select(.value.actions != ["no-op"])] as $o
    | "Changes: \($r | length) resources, \($o | length) outputs",
      ($r[] | "- " + (.change.actions | join(" and "))
        + (if .change.importing then ", import" else "" end)
        + (if .previous_address then ", moved from " + (.previous_address | shown) else "" end)
        + ": " + (.address | shown)),
      ($o[] | "- output: " + .key)' plan.json
  echo
  echo "Read the whole plan before applying it: plans/$here/$sha.txt in $STATE_ACCOUNT"
} >> "$GITHUB_STEP_SUMMARY"
rm -f plan.json
