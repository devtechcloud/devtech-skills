#!/usr/bin/env bash
# Prepare one environment: a store for Terraform's state, two sign-ins for the
# pipeline with no password, a budget, and GitHub's side of it.
#
#   infra/bootstrap.sh test --project shop --repo acme/shop --alert ops@shop.example
#
# That only prints what it would do. Add --go to do it. An Owner of the
# subscription runs it from their own machine, signed in with `az login` and
# `gh auth login`. It is safe to run again.
# shellcheck disable=SC2016 # the $e in single quotes is for jq
set -euo pipefail
cd "$(dirname "$0")/.."
stop() { echo "Stopped: $1" >&2; exit 1; }

environment=${1:-}; [ $# -gt 0 ] && shift
project='' repo='' alert='' go=''
while [ $# -gt 0 ]; do
  case "$1" in
    --project | --repo | --alert) [ $# -gt 1 ] || stop "$1 needs a value"; printf -v "${1#--}" '%s' "$2"; shift 2 ;;
    --go) go=yes; shift ;;
    *) stop "unknown option $1" ;;
  esac
done
[[ "$project" =~ ^[a-z][a-z0-9]{1,7}$ ]] || stop "--project is 2 to 8 small letters and digits, and starts with a letter"
[[ "$repo" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || stop "--repo is owner/name"
[[ "$alert" =~ ^[^@\ \"]+@[^@\ \"]+$ ]] || stop "--alert is the email address that budget alerts go to"

setting() { jq -er --arg e "$environment" "$1" .devtech/cloud.json || stop ".devtech/cloud.json has no $2 for '$environment'"; }
subscription=$(setting '.environments[] | select(.name == $e) | .subscription_id' subscription_id)
name=$(setting '.environments[] | select(.name == $e) | .subscription' subscription)
region=$(setting '.environments[] | select(.name == $e) | .region' region)
budget=$(setting '.environments[] | select(.name == $e) | .monthly_budget' monthly_budget)
tenant=$(setting .tenant tenant)

# Look before touching anything. The sign-in in use must be this subscription's,
# because looking up who you are goes to that sign-in's tenant.
[ "$(az account show --query '[id, name, tenantId]' -o tsv | tr '\t\n' '||' | sed 's/|$//')" = "$subscription|$name|$tenant" ] ||
  stop "Azure's current subscription is not the $name of .devtech/cloud.json. Compare its name, ID and tenant, then: az account set --subscription $subscription"
me=$(az ad signed-in-user show --query id -o tsv)
oidc=$(gh api "repos/$repo/actions/oidc/customization/sub" --jq '"\(.use_default) \(.sub_claim_prefix // "")"')
[ "${oidc%% *}" != false ] || stop "$repo has a sign-in subject of its own making. Set it back to GitHub's default, or write the trust by hand"
prefix=${oidc#* }
[ -n "$prefix" ] || stop "GitHub did not say how it names $repo in a sign-in"
[ -n "$prefix" ] || prefix="repo:$repo"

state_group="$project-$environment-state"
app_group="$project-$environment-app"
short=${subscription//-/}
account="st$project${environment:0:4}${short:0:8}"
root="/subscriptions/$subscription"
account_id="$root/resourceGroups/$state_group/providers/Microsoft.Storage/storageAccounts/$account"

# Run for another repository, this would hand that one the keys to this environment.
for job in plan apply; do
  place=$environment; [ "$job" = apply ] || place="$environment-plan"
  trusted=$(az identity federated-credential show --name github --identity-name "$project-$environment-$job" --resource-group "$state_group" \
    --subscription "$subscription" --query subject -o tsv 2> /dev/null || true)
  [ -z "$trusted" ] || [ "$trusted" = "$prefix:environment:$place" ] ||
    stop "$project-$environment-$job already trusts $trusted. Use another --project, or remove that trust first"
done

run() { # say it, and with --go do it
  printf '+'; printf ' %q' "$@"; echo
  if [ -n "$go" ]; then "$@" > /dev/null; fi
}
patient() { # a new identity or role takes a while to be known everywhere
  printf '+'; printf ' %q' "$@"; echo
  [ -n "$go" ] || return 0
  for _ in 1 2 3 4 5; do "$@" > /dev/null && return 0; sleep "${WAIT:-15}"; done
  stop "Azure kept refusing the last command. Run this again in a few minutes"
}
azure() { run az "$@" --subscription "$subscription"; }
grant() { # identity's principal, its type, role, scope
  patient az role assignment create --assignee-object-id "$1" --assignee-principal-type "$2" --role "$3" --scope "$4" --subscription "$subscription"
}

echo "== $environment: $name ($subscription), $region. State store: $account"
[ -n "$go" ] || echo "== Only showing. Add --go to do it."

echo "== Services this needs"
for service in Microsoft.App Microsoft.Consumption Microsoft.ManagedIdentity Microsoft.Storage; do
  azure provider register --namespace "$service" --wait
done

echo "== State store"
azure group create --name "$state_group" --location "$region" --tags "environment=$environment" managed-by=bootstrap
azure group create --name "$app_group" --location "$region" --tags "environment=$environment" managed-by=terraform
azure storage account create --name "$account" --resource-group "$state_group" --location "$region" --sku Standard_ZRS --kind StorageV2 \
  --min-tls-version TLS1_2 --https-only true --allow-blob-public-access false --allow-shared-key-access false
azure storage account blob-service-properties update --account-name "$account" --resource-group "$state_group" --enable-versioning true \
  --enable-delete-retention true --delete-retention-days 30 --enable-container-delete-retention true --container-delete-retention-days 30
for container in tfstate plans; do
  azure storage container-rm create --name "$container" --storage-account "$account" --resource-group "$state_group"
done
if [ -n "$(az storage account management-policy show --account-name "$account" --resource-group "$state_group" --subscription "$subscription" --query name -o tsv 2> /dev/null || true)" ]; then
  echo "There are clean-up rules already. Left as they are."
else
  azure storage account management-policy create --account-name "$account" --resource-group "$state_group" --policy "$(jq -nc '
  {rules: [{enabled: true, name: "oldPlans", type: "Lifecycle", definition: {filters: {blobTypes: ["blockBlob"], prefixMatch: ["plans/"]},
    actions: {baseBlob: {delete: {daysAfterModificationGreaterThan: 7}}, version: {delete: {daysAfterCreationGreaterThan: 7}}, snapshot: {delete: {daysAfterCreationGreaterThan: 7}}}}}]}')"
fi
azure lock create --name keep-state --lock-type CanNotDelete --resource-group "$state_group" --resource "$account" --resource-type Microsoft.Storage/storageAccounts

echo "== Who may read the plans: you"
for container in tfstate plans; do
  grant "$me" User "Storage Blob Data Reader" "$account_id/blobServices/default/containers/$container"
done

echo "== A role that lets a plan read the app"
role="$project-$environment-plan-reads-app-${short:0:8}" # role names are shared by the whole tenant
allowed=Microsoft.App/containerApps/listSecrets/action
found=$(az role definition list --name "$role" --scope "$root/resourceGroups/$app_group" --subscription "$subscription" --query '[].permissions[].[actions, dataActions][][]' -o tsv 2> /dev/null || true)
if [ "$found" = "$allowed" ]; then
  echo "There is one already. Left as it is."
elif [ -n "$found" ]; then
  stop "the role $role allows something else than $allowed. Look at it before you go on"
else
  azure role definition create --role-definition "$(jq -nc --arg name "$role" --arg scope "$root/resourceGroups/$app_group" --arg action "$allowed" '
    {Name: $name, Description: "Terraform reads a container app together with its secrets", Actions: [$action], AssignableScopes: [$scope]}')"
fi

echo "== Sign-ins with no password: one that plans, one that applies"
branch_rule='{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}'
for job in plan apply; do
  place=$environment; [ "$job" = apply ] || place="$environment-plan"
  identity="$project-$environment-$job"

  # GitHub's branch limit comes first, so that Azure never trusts an open environment.
  echo "+ gh api --method PUT repos/$repo/environments/$place, limited to main"
  if [ -n "$go" ]; then
    gh api --method PUT "repos/$repo/environments/$place" --input - <<< "$branch_rule" > /dev/null
    limits=$(gh api "repos/$repo/environments/$place/deployment-branch-policies" --jq '[.branch_policies[].name] | join(",")')
    if [ -z "$limits" ]; then
      gh api --method POST "repos/$repo/environments/$place/deployment-branch-policies" -f name=main > /dev/null
    elif [ "$limits" != main ]; then
      stop "GitHub's environment $place also allows: $limits. Leave only main, then run this again"
    fi
  fi

  azure identity create --name "$identity" --resource-group "$state_group" --location "$region"
  principal="<$identity's principal ID>" client="<$identity's client ID>"
  if [ -n "$go" ]; then
    principal=$(az identity show --name "$identity" --resource-group "$state_group" --subscription "$subscription" --query principalId -o tsv)
    client=$(az identity show --name "$identity" --resource-group "$state_group" --subscription "$subscription" --query clientId -o tsv)
  fi
  for container in tfstate plans; do
    grant "$principal" ServicePrincipal "Storage Blob Data Contributor" "$account_id/blobServices/default/containers/$container"
  done
  if [ "$job" = plan ]; then
    grant "$principal" ServicePrincipal Reader "$root/resourceGroups/$app_group"
    grant "$principal" ServicePrincipal "$role" "$root/resourceGroups/$app_group"
  else
    grant "$principal" ServicePrincipal Contributor "$root/resourceGroups/$app_group"
  fi
  azure identity federated-credential create --name github --identity-name "$identity" --resource-group "$state_group" \
    --issuer https://token.actions.githubusercontent.com --audiences api://AzureADTokenExchange --subject "$prefix:environment:$place"

  for pair in "AZURE_CLIENT_ID=$client" "AZURE_TENANT_ID=$tenant" "AZURE_SUBSCRIPTION_ID=$subscription" "STATE_ACCOUNT=$account"; do
    run gh variable set "${pair%%=*}" --repo "$repo" --env "$place" --body "${pair#*=}"
  done
done
echo "== Budget: alerts only, it does not stop spending"
budget_url="https://management.azure.com$root/providers/Microsoft.Consumption/budgets/monthly?api-version=2023-05-01"
if answer=$(az rest --method get --url "$budget_url" --query properties.amount -o tsv 2>&1); then
  echo "There is one already, of $answer. Left as it is. Check who it alerts."
elif [ -n "$go" ] && ! [[ "$answer" =~ 404|NotFound|Not\ Found ]]; then
  stop "could not tell whether there is a budget: $answer"
else
  # A new subscription may refuse a budget for its first two days, so this comes last.
  run az rest --method put --url "$budget_url" --body "$(jq -nc --argjson amount "$budget" --arg to "$alert" --arg from "$(date -u +%Y-%m-01T00:00:00Z)" '
    def alert($type; $at): {enabled: true, operator: "GreaterThanOrEqualTo", threshold: $at, thresholdType: $type, contactEmails: [$to]};
    {properties: {category: "Cost", amount: $amount, timeGrain: "Monthly", timePeriod: {startDate: $from},
      notifications: {actual50: alert("Actual"; 50), actual80: alert("Actual"; 80), actual100: alert("Actual"; 100), forecast100: alert("Forecasted"; 100)}}}')" ||
    stop "everything else is ready, but Azure refused the budget. A new subscription can take 48 hours to accept one. Run this again then, before you apply anything"
fi

if [ -n "$go" ]; then echo "== Done"; else echo "== Nothing was changed"; fi
