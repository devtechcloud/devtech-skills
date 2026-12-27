# Terraform

## Layout

One folder for each environment, each with its own state, both calling the same module. Differences between environments are inputs, and few.

```
infra/
  modules/app/
  test/
  production/
```

Separate folders make it plain which environment a change touches, and let each have its own sign-in. Workspaces hide both.

## The start of each folder

```hcl
terraform {
  required_version = "1.16.4" # a plan made by one version is refused by another

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "5.16.0" # exact, so the pull request that changes it names the version you get
    }
  }

  backend "azurerm" {
    storage_account_name = "shoptesttfstate"
    container_name       = "tfstate"
    key                  = "app.tfstate"
    use_azuread_auth     = true
  }
}

variable "subscription_id" {
  type = string
}

provider "azurerm" {
  features {
    key_vault {
      purge_soft_delete_on_destroy = false # the default purges a destroyed vault for good
    }
  }

  subscription_id                 = var.subscription_id
  resource_provider_registrations = "none" # the setup script registers them; the pipeline has no right to
  storage_use_azuread             = true
}
```

Look up the current versions; the ones above are an example. Install the same Terraform version in every job.

Set `subscription_id` in the folder's own `terraform.tfvars` and commit it. That is the subscription Terraform uses, so an offline check on each pull request compares it with the ID in `.devtech/cloud.json`.

Commit `.terraform.lock.hcl`, and run `terraform init -lockfile=readonly` in the pipeline. Every environment moves to a new provider version in the same pull request, and test is applied first.

## State

- A storage account for each environment, in a group of its own: shared keys off, no public blobs, and three things on: versioning, soft delete for blobs, and [soft delete for containers](https://learn.microsoft.com/en-us/azure/storage/blobs/soft-delete-container-overview). The last is a setting of its own, and the pipeline's role can delete the whole container. Practise getting an old state back once.
- A `CanNotDelete` lock on it. [A lock guards the account and not the data in it](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/lock-resources), so it does not replace those three.
- The pipeline signs in with Microsoft Entra ID and has [Storage Blob Data Contributor](https://developer.hashicorp.com/terraform/language/backend/azurerm) on the container only.
- [State and saved plans hold secrets in plain text](https://developer.hashicorp.com/terraform/language/manage-sensitive-data). `sensitive = true` hides a value on screen, not in state. Keep a secret out of state with an ephemeral value (Terraform 1.10) and a write-only argument (1.11), where the provider has one.
- Never edit state by hand. Use `moved`, `import` and `removed` blocks, so that the change is seen in a plan.

## Reading a plan

Read all of it, past the counts. Stop on any of these:

| In the plan | What to do |
|---|---|
| `must be replaced`, `-/+` or `+/-` | Find the line marked `forces replacement`. On a database, storage account, key vault or identity this loses data or access: stop (rule 5). On anything else, name it to the owner and wait (rule 11) |
| `will be destroyed` you did not mean | Look for a renamed resource and add a `moved` block |
| A change you did not make | Somebody changed it by hand. Find out why before you undo it |
| `(known after apply)` on a role or a network rule | Work out the value yourself first |
| Far more changes than the pull request suggests | Check the folder, the subscription and the provider version |

A replacement can often be avoided. Look for the same change made in place by Azure, then bring the code level with it and plan again until it shows no change.

Example, a storage account from GRS to ZRS. Replacing it deletes the files, and [a deleted account cannot be recovered once another has its name](https://learn.microsoft.com/en-us/azure/storage/common/storage-account-recover). [Azure converts it in place, in two steps](https://learn.microsoft.com/en-us/azure/storage/common/redundancy-migration): GRS to GZRS, then GZRS to ZRS. The first can take days to begin, and the page gives the wait before the second. From version 5.4.0 the provider can do a conversion between matching types without a replacement, so make each step a pull request of its own whose plan shows 0 to destroy. Ask as well whether losing the copy in the second region is meant.

Put `prevent_destroy = true` on every data store. It refuses a plan that would destroy the resource, but not one where the whole block was removed from the code. It is a second guard, not the first.

## Bringing in what already exists

1. Write `import` blocks and run `terraform plan -generate-config-out=generated.tf`.
2. Tidy the code until the plan says 0 to add, 0 to change, 0 to destroy. Explain each change you accept.
3. Apply only the import. Change things in a later pull request.

To let something go without destroying it, use a `removed` block with `destroy = false` in its `lifecycle`. The default destroys it.

## Things that surprise people

- `ignore_changes` is right when something else owns that value, such as a switch set by hand. Write down who owns it.
- Changing app settings often restarts the app. Group such changes and pick the time.
- A role takes a few minutes to work after it is granted. A first apply that fails with 403 may be only that. A plan can be applied once, even when it stopped halfway, so make a new one, read it and ask again.
- `.terraform.lock.hcl` covers providers only. Give each module an exact `version`, or a full commit in `ref` when it comes from Git.
- Look for an [Azure Verified Module](https://azure.github.io/Azure-Verified-Modules/) before writing a large module. For two or three resources, plain ones are easier to read.
