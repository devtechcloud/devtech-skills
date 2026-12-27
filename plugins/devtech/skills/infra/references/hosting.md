# Choosing the hosting

## Start from the parts

List what the thing has: pages, an API, scheduled or background work, a database, files, sign-in. Then take the smallest service that fits each part.

| Part | Start with | Move when |
|---|---|---|
| Static site or single-page app | Static Web Apps. The Free plan has no SLA and is meant for personal projects, so a business uses Standard. Its files are served worldwide, so if your region does not offer it, a near one will do | It needs a server for every page |
| API or web server in a container | Container Apps on the Consumption plan. The default minimum is 0 copies: no charge while idle, and the first visitor waits. One without incoming traffic needs a scale rule or a minimum of 1, or [it stops and never starts again](https://learn.microsoft.com/en-us/azure/container-apps/scale-app) | Set a minimum of 1 when that wait matters, and cost it |
| Container images | GitHub's registry, or Azure Container Registry on Basic, which is charged every day | |
| Small functions, timers, queue work | Functions on the Flex Consumption plan | Work runs for long periods: a Container Apps job |
| Relational database | Azure Database for PostgreSQL flexible server, or Azure SQL Database if the team knows it. See below for the size | Measured load needs it |
| Files | Blob Storage | |
| Virtual machines | Only for software that cannot run in the above | |

**The size of the database** is often most of a small product's bill. [Microsoft does not recommend PostgreSQL's burstable tier for production](https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/concepts-compute), because it slows down when its credits run out. For a small product with few users at once it can still be a sensible start. Show the owner both prices and the risk, put an alert on the remaining credits, and let them choose.

**Settle the network before you create anything.** A Container Apps environment [cannot change its network type later](https://learn.microsoft.com/en-us/azure/container-apps/networking), and without a virtual network its outgoing addresses may change, so a database cannot be closed to all but that app by address. For real users' data, start with a virtual network: [network](network.md).

A single region and one database is the right start for most small products. Add a second region when somebody can say what an hour of downtime costs.

## Work out the cost

Use the Azure Retail Prices API. It needs no sign-in, and filter values are case sensitive:

```sh
curl -sG "https://prices.azure.com/api/retail/prices" \
  --data-urlencode "\$filter=serviceName eq 'Azure Container Apps' and armRegionName eq 'uksouth' and priceType eq 'Consumption'"
```

It gives at most 1,000 rows and a `NextPageLink`. Ask in US dollars and convert the total: in other currencies a price by the second is rounded, often to `0.0`, which looks free. Take off the monthly free grant, which the API does not show ([Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/billing)). For a managed platform, read its pricing page today.

Show one table: each part, its size, the monthly cost quiet and busy, and the date of the prices. Count what people forget:

- What runs all day whatever the traffic: databases, private endpoints, firewalls, Front Door.
- Logs, charged by the gigabyte taken in.
- Data going out.
- Test as well as production.
- The hours somebody spends looking after it. Ask who that is and how many a month, and show the line even when it is only a guess.

## A cloud account of your own, or a managed platform

Recommend the person's own Azure account. The reasons to give, in a line or two: the data, sign-ins, network and bill are theirs, one place covers the whole product, and growing does not mean moving.

A managed platform such as Vercel is a fair choice for:

- a small site with no back end of its own;
- a trial that may be thrown away in weeks;
- a team with nobody to look after a cloud account, once the hours are counted.

Say so when one of these fits. Check in the platform's terms, not its pricing page, that its free plan allows business use. Then note what leaving later would take: the features only that platform has, where the data is, and who owns the domain.

Show both costs side by side and give your pick. Say so if the person's own cloud costs more. The choice is theirs.
