# The cloud file: `.devtech/cloud.json`

It says which cloud environments the project has, so that nobody has to guess a subscription. Keep it in Git. It holds names and no secrets. [An example](example-cloud.json), for a made-up shop:

| Key | Value |
|---|---|
| `version` | `1` |
| `provider` | `azure` |
| `tenant` | The tenant's ID, as `az account show --query tenantId` gives it. It is not a secret |
| `tool` | `terraform` or `bicep` |
| `environments` | A list, test first |

Each environment has `name`, `subscription` (its name in Azure), `subscription_id`, `region`, `folder` (where its code is), `monthly_budget` and `currency`.

Use the ID in commands, because two subscriptions can have the same name. It must be the one Terraform is given for that folder. IDs are not secrets.

Check it against Azure before each piece of work. The file is what the project meant; Azure is what is there.
