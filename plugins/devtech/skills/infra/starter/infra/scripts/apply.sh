#!/usr/bin/env bash
# Apply exactly the plan that was read. Never plans again.
set -euo pipefail
[[ "$RUN_ID" =~ ^[0-9]+$ ]] || { echo "::error::The run ID is a number"; exit 1; }
[[ "$ATTEMPT" =~ ^[0-9]+$ ]] || { echo "::error::The run's attempt is a number"; exit 1; }
[[ "$SHA256" =~ ^[0-9a-f]{64}$ ]] || { echo "::error::The SHA-256 is 64 characters, 0-9 and a-f"; exit 1; }
cd "$(dirname "$0")/../$ENVIRONMENT"

store=(--auth-mode login --account-name "$STATE_ACCOUNT" --container-name plans --only-show-errors --output none)
az storage blob download "${store[@]}" --name "$RUN_ID/$ATTEMPT/$SHA256.tfplan" --file tfplan
[ "$(sha256sum tfplan | cut -d ' ' -f 1)" = "$SHA256" ] || { echo "::error::This is not the plan that was read"; exit 1; }

terraform init -input=false -lockfile=readonly -backend-config="storage_account_name=$STATE_ACCOUNT"

# What Terraform prints can hold values, so it goes to the state store too.
result=0
terraform apply -input=false -no-color -lock-timeout=10m tfplan > apply.txt 2>&1 || result=$?
log="$RUN_ID/$ATTEMPT/$SHA256.apply-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT.txt"
az storage blob upload "${store[@]}" --name "$log" --file apply.txt || echo "::warning::Could not keep the apply's text"
if [ "$result" -ne 0 ]; then
  echo "::error::The apply failed and may have stopped halfway. Read plans/$log, then make a new plan"
  exit 1
fi
{
  echo "Applied $SHA256 to $ENVIRONMENT"
  echo
  echo "What Terraform said, with the outputs: plans/$log in $STATE_ACCOUNT"
} >> "$GITHUB_STEP_SUMMARY"
