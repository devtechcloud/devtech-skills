#!/usr/bin/env bash
# The files must agree on which subscription each environment is. No sign-in needed.
set -euo pipefail
cd "$(dirname "$0")/../.."
bad=0
fault() { echo "::error::$1"; bad=1; }

for file in .devtech/cloud.json infra/*/terraform.tfvars .github/workflows/apply-production.yml .github/CODEOWNERS; do
  if grep -q CHANGE-ME "$file"; then fault "$file still has a CHANGE-ME to fill in"; fi
done

jq -e '[.environments[] | [.name, .folder]] == [["test", "infra/test"], ["production", "infra/production"]]' .devtech/cloud.json > /dev/null ||
  fault ".devtech/cloud.json must have test in infra/test, then production in infra/production"
jq -e 'all(.environments[].subscription_id; test("^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"))' .devtech/cloud.json > /dev/null ||
  fault "A subscription_id in .devtech/cloud.json is not an ID"

while IFS=$'\t' read -r name folder id; do
  found=$(sed -nE 's/^subscription_id *= *"([^"]*)".*/\1/p' "$folder/terraform.tfvars")
  [ "$found" = "$id" ] || fault "$name: $folder/terraform.tfvars has another subscription than .devtech/cloud.json"
done < <(jq -r '.environments[] | [.name, .folder, .subscription_id] | @tsv' .devtech/cloud.json)

jq -e '[.environments[].subscription_id] | length == (unique | length)' .devtech/cloud.json > /dev/null ||
  fault "Two environments share a subscription"
[ "$bad" = 0 ] && echo "The files agree"
exit "$bad"
