# Identity and secrets

## Apps

Use a managed identity for everything Azure can sign in for you: storage, databases, Key Vault, queues. Turn shared keys off on a store once nothing uses them, so that nobody goes back to them.

Give each app its own identity, and each identity the narrowest role on the narrowest scope: "read secrets" on one vault, "read and write blobs" on one container. An app never has Owner, Contributor or User Access Administrator.

## The pipeline

- The identity that applies: Contributor on its own resource groups, made for it beforehand.
- The identity that plans: read only, plus the state store. No right on Key Vault's secrets. It may need to list an app's own settings: [why, and how to limit it](pipeline.md#sign-in-without-a-stored-password).
- If it must grant roles, [Role Based Access Control Administrator with a condition](https://learn.microsoft.com/en-us/azure/role-based-access-control/delegate-role-assignments-overview) that lists [the exact roles it may give and the identities it may give them to](https://learn.microsoft.com/en-us/azure/role-based-access-control/delegate-role-assignments-examples), never its own. Without the condition it can make itself Owner. With roles alone, it can give itself the role that reads the secrets.
- Nothing on the backups, and nothing in another environment.

A new role or a new app's identity in the code then fails until an Owner adds it to the list. That is the point: a person sees it.

## People

Everyday access is read only, with the right to read state and plans only for those who review them. Raise it for the task, with Privileged Identity Management if the licence allows. The emergency accounts are in [accounts and cost](accounts-and-cost.md). Have an alert go to somebody whenever one signs in.

## Secrets

Secrets that remain, such as a payment provider's key, go in Key Vault, one vault for each environment.

- Use the vault's Azure RBAC permission model, not access policies, With access policies, [anybody with Contributor on the vault can let themselves read it](https://learn.microsoft.com/en-us/azure/key-vault/general/rbac-access-policy), and the pipeline has Contributor.
- **Terraform makes the vault and the access, never the value.** Otherwise the value is in state. The person puts the value in, from the portal or with a command that reads it from a prompt, so that it is not in the shell history.
- An app reads it by reference at start. Know whether it must restart to see a new value.
- Turn on purge protection for production, and treat it as permanent. [A deleted vault then keeps its name until the retention period ends](https://learn.microsoft.com/en-us/azure/key-vault/general/soft-delete-overview), 90 days by default.
- Never print a secret to check it. Compare its length or a hash.

## Changing a key

1. Find everything that uses it. Ask the logs, not only the code.
2. With two keys, move everything to the second, check, then renew the first. With one, find out whether the service accepts the old and the new together for a while. Many do not, such as a database login's password: make a second login and move to that, or agree a time for a short stop. A new version in Key Vault does not keep the old password working.
3. Check that the old one is refused.

If a secret has been in Git, a log, a chat, or a plan shown outside the state store, change it now. Removing it from the history comes after and is not a substitute.
