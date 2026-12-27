# Network

## How private it needs to be

Start with who must reach each part, and write it down before you draw a network.

| Need | Do this | Cost |
|---|---|---|
| A trial, or data that is public anyway | Public addresses with TLS, sign-in on every store, shared keys off | Little |
| A product with real users' data | The app and its database in one virtual network, the database with no public address, other stores as above | Little more, if chosen at the start |
| Health or payment data, or a customer who asks | As above, with private endpoints for every store and public access off | Each private endpoint is charged by the hour, in each environment |
| A link to an office or another network | A VPN gateway | Runs all day |

Private endpoints also take the stores away from GitHub's own runners and from people's laptops. Settle how the pipeline and an engineer will reach them before you close public access, or the next apply locks you out. If that means a runner of your own, read [the pipeline page](pipeline.md#your-own-runners) first.

Choose the network when you create the app's environment and the database. A Container Apps environment [cannot change its network type](https://learn.microsoft.com/en-us/azure/container-apps/networking), and a PostgreSQL server [cannot move to another network](https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/concepts-networking-private), so changing your mind means building again and moving the data.

"Allow Azure services" on a database [lets in connections from other customers' subscriptions](https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/concepts-networking-public), not only yours. Leave it off.

## Address ranges

Pick ranges that do not overlap with test, production, the office or a customer, even with no link planned. They are hard to change later. Leave room: some services need a subnet of their own, with a minimum size.

## DNS and certificates

- The person's organisation owns the domain, at a registrar the person can sign in to.
- Use certificates the platform renews by itself. Put an alert on the expiry of any that it does not.
- For a move: lower the record's lifetime a day before, keep the old site running, change the record, watch both, then raise it again.
- When you delete a service, delete its DNS record first. A record left pointing at a free name lets a stranger take it.

## Front door and firewall

Front Door with a web application firewall is worth its fixed monthly cost for a public app with sign-in or payments, or users far apart. A small site can wait.

- Run a new firewall in detection mode, read what it would have blocked, then turn on prevention. After that, try a new custom rule with the `Log` action and change it to `Block` later. [The mode belongs to the policy](https://learn.microsoft.com/en-us/azure/web-application-firewall/afds/afds-overview), so going back to detection to try one rule stops the others from blocking.
- Close the way round it: the app accepts traffic only from your Front Door, checked by its ID header as well as by address.
- Test a payment, a sign-in and a file upload after each rule change. Those are what a firewall breaks.
