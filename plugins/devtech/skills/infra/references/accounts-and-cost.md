# Accounts and cost

## Setting up from nothing

1. **The person** creates the Azure account with a work address they will keep, adds the card and turns on two-step sign-in. You never do this for them.
2. **A second person who can get in.** Owner of a subscription cannot reset a lost sign-in; a Global Administrator of the tenant can. Have [two emergency Global Administrator accounts](https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/security-emergency-access) with strong sign-in, kept apart, and a second Owner on each subscription.
3. **Two subscriptions**, test and production. They separate cost, access and mistakes. The tenant is shared.
4. **A budget on each**, with alerts to a person at 50, 80 and 100 percent of actual cost and at 100 percent of forecast. A new subscription may need up to 48 hours before it accepts one, so do not launch until it is there.
5. **The state store and the pipeline's sign-in** for each subscription: [terraform](terraform.md) and [pipeline](pipeline.md). An Owner runs this once, from their own machine, because the pipeline cannot give itself rights. Write it as a script that checks first and changes only what is missing, so that it is safe to run again.
6. **`.devtech/cloud.json`**: [format](cloud-file.md).

Tell the person both of these, in these words or plainer:

- [A budget sends alerts. It does not stop spending](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets), and costs are compared with it once a day.
- [Pay-as-you-go has no spending limit](https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/spending-limit). A new free account has one until it is upgraded, and stops its services when the credit is spent. Upgrade before launch.

So limit what can grow. Set the highest number of copies on every app and function, because the defaults are high ([Container Apps: 10](https://learn.microsoft.com/en-us/azure/container-apps/scale-app)). Cap the logs by the day, and use fixed sizes for databases. Work out the bill with everything at its limit, and show the owner that figure too.

## Regions, names and tags

- Pick one region: near the users, allowed for their data, and with every service you need. Check that before you name anything, because moving later means building again.
- One name pattern for all environments, with only the environment part different: `shop-test-api`, `shop-production-api`. Storage accounts and key vaults have names unique across Azure and short limits, so check those first.
- Put things that live and die together in one resource group. Keep the state store and the backups in groups of their own.
- Tag each group with `environment`, `owner` and `managed-by`. Tag resources too when you need cost by part.

## Finding waste

Sort the last full month by cost and look at the top ten. The usual finds: disks and addresses left after a machine was deleted, test running at production's size day and night, logs kept at the chattiest level, old snapshots, and a premium tier chosen for one feature nobody uses.

Give each find as: what it is, the monthly cost, what would be lost, and the command. The person deletes. Look at reserved prices only after two or three steady months.
