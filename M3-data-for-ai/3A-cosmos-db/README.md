# 3A · Azure Cosmos DB for NoSQL

Our made-up online shop SketchCart has a support chat, and it keeps its conversations in a database. This section stores those conversation records in Azure
Cosmos DB for NoSQL, partitioned by conversation, and reads, queries, updates, measures and watches them from Python. Every record
looks like this:

```json
{
  "id": "message-001",
  "conversationId": "chat-101",
  "role": "user",
  "message": "How do I reset my password?",
  "status": "new",
  "createdAt": "2026-03-02T09:00:00Z"
}
```

The partition key is `/conversationId`. `createdAt` is there so the indexing lab has something to sort by, and the eight sample
records are spread over three days (2 to 4 March) so the grouping query has more than one window to show.

![What you build in this section: a Cosmos DB account with the conversations container, made with the Azure CLI and used by Python scripts signed in with Microsoft Entra](images/what-you-build.png)

## Starting state

Nothing exists yet. The account, the database and the container are what the first labs teach, so there is no `setup.sh`.
Everything this section creates goes in one resource group, `rg-demo-ai200-cosmos`.

You need an Azure subscription, the Azure CLI signed in (`az login`) and Python 3.13. Set up Python once, in this folder:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # you fill in COSMOS_ENDPOINT in the lab "Connect to Cosmos DB from Python using DefaultAzureCredential"
                                 # skip this line if you ran start-at.sh: it has written .env, and this would overwrite it
```

## Lectures

| Lecture | Files |
|---|---|
| Overview: Azure Cosmos DB for NoSQL | no files: a concept |
| Cosmos DB: accounts, databases, containers and items | no files: a concept (the table of [where each setting lives](#where-each-setting-lives)) |
| Understanding partition keys and data distribution | no files: a concept (the table of [what a query visits](#what-a-query-visits)) |
| Create a Cosmos DB account, database and container | this README, [the first lab](#create-a-cosmos-db-account-database-and-container) |
| Add and query conversation records using Data Explorer | this README, [data/conversations.json](data/conversations.json) |
| Connect to Cosmos DB from Python using DefaultAzureCredential | [01-connect.py](01-connect.py), [.env.example](.env.example), [requirements.txt](requirements.txt) |
| Create and read conversation records using the Python SDK | [02-create-read.py](02-create-read.py), [data/triggers/setDefaultStatus.js](data/triggers/setDefaultStatus.js) |
| Query, update and delete records using the Python SDK | [03-query-update-delete.py](03-query-update-delete.py) |
| Expire items automatically with time to live (TTL) | [07-ttl.py](07-ttl.py), [the section below](#expire-items-automatically-with-time-to-live-ttl) |
| Understanding request units and query costs | no files: a concept (the [notes before the measuring lab](#measure-composite-index-performance-using-request-units)) |
| Cosmos DB indexing policies | no files: a concept (the same notes) |
| Composite indexes: sort and filter by several properties | no files: a concept (the [notes on composite indexes](#composite-indexes-sort-and-filter-by-several-properties)) |
| Measure composite index performance using request units | [04-measure-ru.py](04-measure-ru.py), [indexing-policy.json](indexing-policy.json), [indexing-policy-mixed.json](indexing-policy-mixed.json), [indexing-policy-selective.json](indexing-policy-selective.json) |
| Understanding Cosmos DB consistency levels | [06-consistency.py](06-consistency.py), [the section below](#understanding-cosmos-db-consistency-levels) |
| Change feed and the change feed processor | no files: a concept (the [notes before the change feed lab](#change-feed-and-the-change-feed-processor)) |
| Read new and updated conversations using the change feed | [05-change-feed.py](05-change-feed.py) |

**Starting later in the section?** Each lab continues from the one before it. `start-at.sh` makes everything the labs before yours make,
with the same commands and the same scripts, and writes the names (`GROUP`, `ACCOUNT`, `COSMOS_ENDPOINT`) into `.env`; then run `source .env`.
The stage `records` runs a script, so it needs the Python environment above, activated.
If your subscription has no free-tier Cosmos DB account yet, put `FREE_TIER=true` in front of `./start-at.sh` to ask for the free tier.

| Lab | What it starts from |
|---|---|
| Create a Cosmos DB account, database and container | nothing |
| Add and query conversation records using Data Explorer, Connect to Cosmos DB from Python using DefaultAzureCredential | the empty `conversations` container, or `./start-at.sh container` |
| Create and read conversation records using the Python SDK | the container and your data role, or `./start-at.sh role` |
| Query, update and delete records using the Python SDK, Expire items automatically with time to live (TTL) | the eight records and the trigger, or `./start-at.sh records` |
| Measure composite index performance using request units, Understanding Cosmos DB consistency levels, Read new and updated conversations using the change feed | the same: `./start-at.sh records` |

### Where each setting lives

A Cosmos DB account holds databases, a database holds containers, a container holds items. Each level owns some settings:

| Level | Settings that live there |
|---|---|
| Account | default consistency level, regions, free tier |
| Database | optional shared throughput (RU/s for all its containers) |
| Container | partition key, indexing policy, default time to live, its own throughput (manual or autoscale) |
| Item | the record itself, and an optional `ttl` of its own (it works only when the container has a default time to live; `-1` is enough) |

The Python SDK has one object for each level you work with, created in this order:

| Step | Python | The .NET SDK calls it |
|---|---|---|
| 1. The account, with an endpoint and a credential | `CosmosClient` | `CosmosClient` |
| 2. A database, found by its name | `DatabaseProxy` (from `client.get_database_client(name)`) | `Database` |
| 3. A container, found by its name | `ContainerProxy` (from `database.get_container_client(name)`) | `Container` |
| 4. Items and queries | `container.create_item`, `container.query_items`, and the rest | the same calls on `Container` |

Shared throughput is set on the database. Item reads, writes and queries are calls on the container. The indexing policy is a
container setting, not an object you call to read or write items.

### Create a Cosmos DB account, database and container

In the portal:

1. **Create a resource**, then **Azure Cosmos DB**, then **Azure Cosmos DB for NoSQL**, then **Create**.
2. On **Basics**: your subscription, the resource group `rg-demo-ai200-cosmos` (create it here), an account name, a
   location, and **Capacity mode: Provisioned throughput**. The account name is lowercase letters, numbers and hyphens, and it
   has to be unique across Azure, because it becomes your endpoint (`https://<account-name>.documents.azure.com`).
3. **Apply Azure Cosmos DB free tier discount**: choose **Apply** if the option is there. You get the first 1000 RU/s and 25 GB free, and only one
   account per subscription can have it. It can only be chosen when the account is created. Leave the option that limits the total
   account throughput unselected: the autoscale example below (5,000 RU/s) would be refused.
4. **Review + create**, **Create**, wait for the deployment, then **Go to resource**.
5. Open **Data Explorer**, then **New Container**: create a new database `support` (leave "Share throughput across containers"
   unchecked), container id `conversations`, **partition key** `/conversationId`, manual throughput 400 RU/s. If you check "Share
   throughput across containers", the RU/s are put on the database and every container made without a number of its own shares them.
   This option may be missing from the form; the CLI commands under [where throughput lives](#where-throughput-lives) still make a
   shared database.

If you used the portal, set the two names in your terminal. The scratch commands below and the role command later need them:

```bash
GROUP=rg-demo-ai200-cosmos
ACCOUNT=<the account's name>
```

The same thing with the CLI. The account is created with the Session consistency level, the default for a new account, and the
last command reads it back:

```bash
GROUP=rg-demo-ai200-cosmos
LOCATION=eastus2
ACCOUNT=cosmos-sketchcart-$RANDOM$RANDOM

az group create --name "$GROUP" --location "$LOCATION"

az cosmosdb create --name "$ACCOUNT" --resource-group "$GROUP" \
  --locations regionName="$LOCATION" failoverPriority=0 --default-consistency-level Session
# Add  --enable-free-tier true  to the command above if your subscription has no free-tier account yet.

az cosmosdb sql database create --account-name "$ACCOUNT" --resource-group "$GROUP" --name support

az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name conversations --partition-key-path /conversationId --throughput 400

az cosmosdb show --name "$ACCOUNT" --resource-group "$GROUP" --query consistencyPolicy
```

The last command prints the account's consistency policy: the default level, `Session`, and the two staleness numbers that only
the bounded staleness level uses. This is the account default that the consistency section below changes.

The partition key cannot be changed after the container exists. A different key means a new container and moving the data.
Names cannot be renamed either.

#### Where throughput lives

Throughput (RU/s) can sit on a container, or on a database that its containers share. This two-minute detour uses scratch
databases, so `support` and `conversations` stay as they are. First, throughput on the database. The two containers have no
`--throughput`, so they share the database's 400 RU/s:

```bash
az cosmosdb sql database create --account-name "$ACCOUNT" --resource-group "$GROUP" --name scratch --throughput 400
az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name scratch --name one --partition-key-path /conversationId
az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name scratch --name two --partition-key-path /conversationId
az cosmosdb sql database throughput show --account-name "$ACCOUNT" --resource-group "$GROUP" --name scratch
```

The throughput belongs to the database: neither container has a number of its own, and no container is promised a share. A
container can also be given its own throughput inside a shared database, and a container with its own throughput cannot be
turned into a shared one later (or the other way round): you move the data to a new container.

Second, autoscale on one container. You set the maximum, and the container scales between 10 percent of it and the maximum:
for 5,000 RU/s that is 500 to 5,000 RU/s.

```bash
az cosmosdb sql database create --account-name "$ACCOUNT" --resource-group "$GROUP" --name scratch-auto
az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name scratch-auto --name auto --partition-key-path /conversationId --max-throughput 5000
az cosmosdb sql container throughput show --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name scratch-auto --name auto
```

In the portal, open **Data Explorer**, then `auto`, then **Scale & Settings**: it shows autoscale and the maximum you set. The
floor is 10 percent of that maximum: 500 RU/s here, not the 400 RU/s of a small manual container. Delete both scratch databases when you
have looked:

```bash
az cosmosdb sql database delete --account-name "$ACCOUNT" --resource-group "$GROUP" --name scratch --yes
az cosmosdb sql database delete --account-name "$ACCOUNT" --resource-group "$GROUP" --name scratch-auto --yes
```

### Add and query conversation records using Data Explorer

Data Explorer is the web page inside the account that views and edits items. No role is needed here: while key-based
authentication is on, Data Explorer uses the account key.

1. In **Data Explorer**, expand `support`, then `conversations`, then **Items**.
2. **New Item**. Paste one record from [data/conversations.json](data/conversations.json) (one `{ ... }` object, not the whole
   array) and **Save**. Do the same for `message-002`, `message-004` and `message-006`, so you have `message-001`, `message-002`,
   `message-004` and `message-006`. The next labs expect exactly these four, and they fall on more than one day.
3. **New SQL Query**. The editor opens with `SELECT * FROM c`. Run it once: all your records come back. Then run:

   ```sql
   SELECT * FROM c WHERE c.conversationId = "chat-101"
   ```

4. **Query Stats** shows the request charge of the query you just ran. Run it twice: the same query on the same data costs the
   same both times.

Data Explorer cannot do a point read; a query that filters on the id and the partition key is still a query. The Python
lab shows the difference.

#### What a query visits

Run two more queries and read **Query Stats** after each:

```sql
SELECT * FROM c WHERE c.conversationId > "chat-101"
SELECT * FROM c WHERE c.status = "new"
```

| Query | Partitions it visits |
|---|---|
| `c.conversationId = "chat-101"` (equals the partition key) | one logical partition |
| `c.conversationId > "chat-101"` (a range on the partition key) | every partition: a range matches many key values |
| `c.status = "new"` (a property that is not the partition key) | every partition: the key is not named |

Only an equality on the whole partition key sends the query to one partition. The other two are cross-partition queries. With a
handful of records the charges are small. A small container like this one usually has a single physical partition, so all three
queries go to the same place and their charges are close. What matters is which partitions the query has to visit, and that it grows with the data.

Next, count the messages in two-day windows:

```sql
SELECT COUNT(c.createdAt) AS messages, DateTimeBin(c.createdAt, 'day', 2) AS twoDayWindow
FROM c
GROUP BY DateTimeBin(c.createdAt, 'day', 2)
```

`DateTimeBin` rounds a date down to the start of a window, here a window two days wide. The same expression is in `SELECT` and in
`GROUP BY`, because the query groups by the window and has to show it. `DateTimePart` is different: it extracts one part of a date
(such as the day number) and does not make windows. The windows start from a default origin, 1 January 1970 (the Unix epoch), so
2 and 3 March 2026 fall in one window and 4 March starts the next. The optional fourth argument is a different origin, for
example the day a campaign started:

```sql
SELECT COUNT(c.createdAt) AS messages, DateTimeBin(c.createdAt, 'day', 2, '2026-03-02T00:00:00.0000000Z') AS twoDayWindow
FROM c
GROUP BY DateTimeBin(c.createdAt, 'day', 2, '2026-03-02T00:00:00.0000000Z')
```

This gives the same windows as before, because 2 March already starts a window. To see the windows move, write
`'2026-03-01T00:00:00.0000000Z'` in both places. The windows are then 1 to 2 March and 3 to 4 March: your four records give 2 and 2
(all eight records give 3 and 5).

### Connect to Cosmos DB from Python using DefaultAzureCredential

The Python scripts sign in with Microsoft Entra, so there is no key and no connection string anywhere in this folder.

First fill in `.env`. Copy the **URI** from the account's **Overview** page in the portal into `COSMOS_ENDPOINT`. With `GROUP` and
`ACCOUNT` set, the CLI prints the same value:

```bash
az cosmosdb show --name "$ACCOUNT" --resource-group "$GROUP" --query documentEndpoint --output tsv
```

`DefaultAzureCredential` tries several ways to sign in. This line makes it use only your `az login`, so you know which identity the
program has (set it again in every new terminal):

```bash
export AZURE_TOKEN_CREDENTIALS=AzureCliCredential
```

Run the program once now, before you have a data role:

```bash
python 01-connect.py
```

It ends in `403 Forbidden`, even if you are the owner of the account. The message names the identity that was refused:
`principal [<object id>]`. That ID is the one the role is for, and the first command below prints the same ID. Cosmos DB has its own data roles, separate from the Azure
roles. Give yourself the built-in **Cosmos DB Built-in Data Contributor** role (it can read and write items, run queries and read
the change feed). `GROUP` and `ACCOUNT` must be set in this terminal, as in the first lab, or loaded with `source .env` if
`start-at.sh` wrote that file:

```bash
ME=$(az ad signed-in-user show --query id --output tsv)

az cosmosdb sql role assignment create \
  --resource-group "$GROUP" --account-name "$ACCOUNT" \
  --role-definition-id 00000000-0000-0000-0000-000000000002 \
  --principal-id "$ME" \
  --scope "/"
```

`--scope "/"` is the whole account; a narrower scope is `/dbs/support/colls/conversations`. When the code runs in Azure, give the
same role to the app's managed identity (use its principal id in `--principal-id`). The portal has no page for these data roles,
and **Access control (IAM)** does not list them.

A new role takes a few minutes to apply, and it can work once and be refused once more in that time. Then run `python 01-connect.py` again:

```text
Connected to https://<your-account-name>.documents.azure.com:443/
Databases: ['support']
Container: conversations | partition key: ['/conversationId']
```

Open `01-connect.py` and read the three lines that build the objects: `CosmosClient` for the account, `get_database_client` for
the `DatabaseProxy`, `get_container_client` for the `ContainerProxy`. Every other script of this section starts with the same three
lines.

The two kinds of role do different jobs. Azure's management roles, such as **Cosmos DB Operator**, provision accounts, databases and
containers. The **Cosmos DB Operator** role is made so that it cannot read the account keys and connection strings, and it cannot
read items either. A data role such as Data Contributor reads and writes items and cannot provision anything. Look at what the
Operator role leaves out:

```bash
az role definition list --name "Cosmos DB Operator" --query "[0].permissions[0].notActions"
```

In the portal: your resource group > **Access control (IAM)** > **Roles**, search for **Cosmos DB Operator**, and open its permissions as
JSON.

The list holds the actions that read or change the keys and connection strings (`listKeys`, `listConnectionStrings`,
`readonlyKeys`, `regenerateKey`). It also holds `sqlRoleAssignments/write`, so the Operator cannot give itself a data role
either. One caution: `notActions` is not a deny rule. If the same person also holds another role that
allows those actions (Owner, for example), the Operator role does not stop them.

The scripts only read and write items. They never create a database or a container, because with a data role alone Cosmos DB
refuses that (a 403 with substatus 5300). The account, the database and the container are made with the portal or the CLI, as
above.

**Always Encrypted, in three lines.** It encrypts chosen properties inside the client, so Cosmos DB never sees them in plain text.
The order matters: first a customer-managed key (CMK) in Azure Key Vault; then a data encryption key (DEK), which the SDK creates,
wraps with the CMK and stores in Cosmos DB; then a container created with an encryption policy that names the properties and the
DEK. The client carries a key resolver to reach the vault. Microsoft Learn shows this for .NET, Java and JavaScript and has no
Python version, so this course explains it and does not run it. The vault itself is covered in the Key Vault section of the
module on security, earlier in the course.

### Create and read conversation records using the Python SDK

A pre-trigger fills in a missing property before an item is saved. [data/triggers/setDefaultStatus.js](data/triggers/setDefaultStatus.js)
gives a record that has no `status` the status `new`. A trigger is a container setting that you create in Data Explorer or with the
CLI, not from the Python scripts.

Run the program once before the trigger exists:

```bash
python 02-create-read.py
```

It prints `exists` for the records you added in Data Explorer (`message-001`, `002`, `004` and `006`) and `created` for the others.
The last line reports `pre-trigger call failed`, because there is no trigger yet.

Now create the trigger. In the portal: **Data Explorer** > `support` > the menu of `conversations` > **New Trigger**. **Trigger Id**
`setDefaultStatus`, **Trigger Type** `Pre`, **Trigger Operation** `Create`, the body from
[data/triggers/setDefaultStatus.js](data/triggers/setDefaultStatus.js), then **Save**. The other way is the CLI:

```bash
az cosmosdb sql trigger create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --container-name conversations --name setDefaultStatus \
  --type Pre --operation Create --body @data/triggers/setDefaultStatus.js
```

Read the JavaScript line by line. It has four pieces, and the same four pieces answer the exam's version of this trigger:

1. `getContext().getRequest()` gets the request, which holds the item on its way in; `getBody()` returns that item.
2. `!("status" in item)` tests whether the property exists at all, so a record that already has a status keeps it.
3. `item["status"] = "new"` sets the default.
4. `request.setBody(item)` puts the changed item back, so that is what gets saved.

A trigger never runs by itself. The call that saves the item has to name it, which `02-create-read.py` does with
`pre_trigger_include="setDefaultStatus"`. (Server-side code in Cosmos DB is JavaScript whichever SDK you call it from. In the .NET
SDK the same name goes in the request options of the create call.)

Run the program again:

```bash
python 02-create-read.py
```

The eight records of [data/conversations.json](data/conversations.json) are all there now, so every `create_item` answers 409,
because the id already exists in that partition. Then the program does a point read: `read_item` with the id and the
partition key value (`chat-101`, not the property name). It prints the properties Cosmos DB added to the item (`_etag`, `_ts`
and others), and shows a 404 for an id that does not exist. The last step creates one record with no status, naming the
trigger, and prints what came back:

```text
trigger added status: new
```

The script then deletes that record again.

### Query, update and delete records using the Python SDK

```bash
python 03-query-update-delete.py
```

- A parameterized query inside one partition (`partition_key="chat-101"`), then one across all partitions
  (`enable_cross_partition_query=True`).
- A `>` on the partition key, once scoped to `chat-101` (nothing comes back: one partition cannot answer a range) and once across
  partitions, each with its request charge.
- The messages per two-day window. `DateTimeBin` gives the window of each message, and Python counts them, because the Python library
  does not support `GROUP BY` across partitions (Data Explorer does). With the eight sample records you get two windows: 2 and 3 March
  together, and 4 March.
- `replace_item` with the item's `_etag`: it succeeds, and the same call with an old `_etag` is refused with 412.
- `patch_item` changes one property without sending the whole item.
- `delete_item` takes the id and the partition key value, like a point read. A second run says the record is already gone.

Run the program a second time, and it shows what the first run changed: only `message-004` and `message-006` still have the status
`new`, the range across partitions finds four messages after `chat-101`, the window of 4 March has one message less, and the delete
of `message-008` answers 404.

To see the numbers of the first run again, delete `message-001` and `message-003` in Data Explorer, then run `python 02-create-read.py`.

Run this script before you seed records in the measuring lab: the seed records add more days, and so more windows.

### Expire items automatically with time to live (TTL)

Time to live (TTL) deletes items by age, in seconds since they were last modified. It is set in two places, and the two work together:

| Container default TTL | An item with no `ttl` | An item with `"ttl": 5` | An item with `"ttl": -1` |
|---|---|---|---|
| missing (TTL is off) | never expires | never expires: the item's `ttl` is ignored | never expires |
| `-1` (on, no default expiry) | never expires | expires after 5 seconds | never expires |
| `20` | expires after 20 seconds | expires after 5 seconds | never expires |

`-1` is the value that means never. `0` does not: an item's `ttl` has to be `-1` or a positive whole number. TTL needs indexing:
it cannot be turned on while the container's indexing mode is none. An expired item stops appearing in query results at once; the delete itself runs in the
background.

A throwaway container with a default TTL of 20 seconds shows it. Do not set a default TTL on `conversations`.

In the portal: **Data Explorer** > **New Container**, the existing database `support`, container id `ttl-demo`, partition key
`/conversationId`, manual throughput 400 RU/s. Then `ttl-demo` > **Scale & Settings** > **Settings** > **Time to Live**: **On**,
20 seconds, **Save**. Run the program:

```bash
python 07-ttl.py
```

At the end, delete the container: the menu of `ttl-demo` > **Delete Container**. The other way is the CLI, which creates the
container, runs the program and deletes the container:

```bash
az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name ttl-demo --partition-key-path /conversationId --throughput 400 --ttl 20
python 07-ttl.py
az cosmosdb sql container delete --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name ttl-demo --yes
```

The program prints:

```text
after about 10 seconds (ttl 5 is over, the container's 20 is not):
  follows-container : still there
  short : expired
  never : still there
after about 30 seconds (the container's 20 seconds are over too):
  follows-container : expired
  short : expired
  never : still there
```

The item with no `ttl` follows the container, the item with `"ttl": 5` goes sooner, and the item with `"ttl": -1` stays even
though the container has a default of 20 seconds. That last pair is the one to remember.

### Measure composite index performance using request units

Two notes first, because the numbers this lab prints only make sense with them.

**Request units.** A request unit (RU) is one currency for reads, writes and queries; RU/s is how many of them you can use in a
second. A point read (id and partition key) is the cheapest call.
A query that has to visit every partition pays for every partition. A write pays for every indexed path, so a record with many
properties costs more to write when every property is indexed. Autoscale never goes below 10 percent of its maximum: a container
with a maximum of 5,000 RU/s has a floor of 500 RU/s. Reads at the Strong and bounded staleness levels cost about twice as many
RUs as reads at the weaker levels, which is one reason to choose the weakest level that meets the need.

**Indexing policies.** By default every path of every item is indexed. A policy has to name the root, `/*`, in one of two ways:

| Strategy | What you write | When to use it |
|---|---|---|
| Include the root, exclude what you do not need | `includedPaths: /*`, `excludedPaths: ...` | the default; new properties are indexed on their own |
| Exclude the root, include only what you query | `excludedPaths: /*`, `includedPaths: /status/?, ...` | selective indexing: cheaper writes when a record has many properties and queries use a few |

With the second strategy the partition key path is not indexed unless you include it yourself. When an included path and an excluded
path overlap, the more precise path wins. A path to one value ends in `/?`. The file has to be valid JSON and carry
`indexingMode`; a policy with a missing property or a bracket that does not close is refused.

A filter on a path that is not indexed still works and costs more; an `ORDER BY` on a path that is not indexed is refused.
To replace an index, add the new one, wait until it is built, and only then remove the old one.

#### Composite indexes: sort and filter by several properties

A query with `ORDER BY` on two or more properties needs a composite index. Its paths are in order and each one has a direction. The
index serves the same order, and the exact opposite order on every path:

| Composite index | `ORDER BY` | Served? |
|---|---|---|
| `(status asc, createdAt asc)` | `status, createdAt` | yes |
| `(status asc, createdAt asc)` | `status DESC, createdAt DESC` | yes (the exact opposite) |
| `(status asc, createdAt asc)` | `status, createdAt DESC` | no: mixed directions need their own index |
| `(status asc, createdAt asc)` | `createdAt, status` | no: the order of the paths matters |

For a filter plus a sort, put the equality filter first in the index and the range filter last, and name the filtered property in
the `ORDER BY` too (`ORDER BY c.status, c.createdAt`), or the query does not use the composite index for the sort.

Adding or removing indexes runs online and uses RUs. Removing an index takes effect at once; adding one takes time, and a query
only uses it when the build has finished.

#### The measuring lab

[04-measure-ru.py](04-measure-ru.py) prints the request charge (RUs) of a point read, of the write of a record with 30
properties, and of four queries:

| | Query | What it needs |
|---|---|---|
| A | `WHERE c.status = @value ORDER BY c.createdAt` | works with the default index |
| B | `WHERE c.status = @value ORDER BY c.status, c.createdAt` | a two-property `ORDER BY` needs a composite index |
| C | `WHERE c.status = @value ORDER BY c.status, c.createdAt DESC` | mixed directions need their own composite index |
| D | `WHERE c.message = @value` | an index on `/message` (the default has one; a selective policy does not) |

With eight records the charges are tiny. Add more first, then take the "before" measurement with the default policy:

```bash
python 04-measure-ru.py --seed 500
```

```text
added 500 records
point read   : <n.nn> RU
write (30 props): <n.nn> RU
query A      : <n> items, <n.nn> RU
query B      : refused (<status>) <message from Cosmos DB>
query C      : refused (<status>) <message from Cosmos DB>
query D      : <n> items, <n.nn> RU
```

Use `--seed 500` for the first run only. Queries A, B and C also count `probe-1`, the record of 30 properties that the program
writes.

**Step 1: a composite index.** [indexing-policy.json](indexing-policy.json) is the default policy plus one composite index, `status`
ascending then `createdAt` ascending. Changing a container is a control-plane operation, so the Python data role is refused. In the
portal: **Data Explorer** > `conversations` > **Scale & Settings** > **Indexing Policy**, replace the whole policy with the file,
**Save**, and wait until the progress line is gone. The other way is the CLI:

```bash
az cosmosdb sql container update --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name conversations --idx @indexing-policy.json
```

The new index is built in the background and uses RUs. Queries only use it when the build has finished, so if query B is still
refused, wait a little and run the script again:

```bash
python 04-measure-ru.py
```

Query B now works and query C is still refused: the index serves `ascending, ascending` and its exact opposite, not a mix.

**Step 2: the mixed direction.** [indexing-policy-mixed.json](indexing-policy-mixed.json) adds a second composite index, `status`
ascending then `createdAt` descending. This is the whole policy, with its `indexingMode` and its brackets in balance:

```json
{
  "indexingMode": "consistent",
  "automatic": true,
  "includedPaths": [
    { "path": "/*" }
  ],
  "excludedPaths": [
    { "path": "/\"_etag\"/?" }
  ],
  "compositeIndexes": [
    [
      { "path": "/status", "order": "ascending" },
      { "path": "/createdAt", "order": "ascending" }
    ],
    [
      { "path": "/status", "order": "ascending" },
      { "path": "/createdAt", "order": "descending" }
    ]
  ]
}
```

Replace the policy with this file in the portal as in step 1, or with the CLI:

```bash
az cosmosdb sql container update --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name conversations --idx @indexing-policy-mixed.json
```

Then measure again:

```bash
python 04-measure-ru.py
```

Query C works once the build has finished. A composite index makes some queries cheaper or possible, and every extra index makes
writes cost a little more. The size of the difference depends on your data; it is whatever your own run prints.

**Step 3: selective indexing.** [indexing-policy-selective.json](indexing-policy-selective.json) excludes the root and includes only
the three paths the queries use (`conversationId`, which is the partition key, `status` and `createdAt`), with the same two composite
indexes. Replace the policy in the portal, or with the CLI:

```bash
az cosmosdb sql container update --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name conversations --idx @indexing-policy-selective.json
```

Then measure again:

```bash
python 04-measure-ru.py
```

The write of the 30-property record is cheaper, because most of its properties are no longer indexed. Queries A, B and C use paths that are
still indexed, so they keep working. Query D filters on `message`, which is no longer indexed, so Cosmos DB scans and the query costs
more. That is the trade: selective indexing cuts write RUs and makes a query on an unindexed property expensive, so index the
properties the queries filter and sort by, then compare both the write charge and the charge of a representative query.

Put the first policy back, so the next lessons start from the same state. In the portal, use `indexing-policy.json` again, or:

```bash
az cosmosdb sql container update --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name conversations --idx @indexing-policy.json
```

Run `python 04-measure-ru.py` once more: the write and query D go back to the charges of step 1, and query C is refused again.

### Understanding Cosmos DB consistency levels

When data is copied to several regions, a read can reach a copy that is behind. The consistency level says how far behind a read is
allowed to be. Cosmos DB has five levels, from strongest to weakest:

| Level | What a read is guaranteed |
|---|---|
| Strong | the latest committed write, in every region |
| Bounded staleness | a lag of less than K versions or T seconds, whichever comes first |
| Session | your own writes, within one session (the default) |
| Consistent prefix | changes saved in one transaction are seen together; single writes behave as with Eventual |
| Eventual | nothing about order or time |

Two levels give a lag you can state: Strong (no lag) and bounded staleness (a defined lag). Session and eventual give no bound on
how far another client is behind. Bounded staleness has minimums for K and T: 10 writes or 5 seconds on a single-region account,
and 100,000 writes or 300 seconds on an account with several regions. That is why it cannot promise "no more than one version
behind". Choose the weakest level that meets the need, because stronger levels cost more: Strong and bounded staleness reads cost
about twice the RUs, and Strong adds write latency across regions. An account with several write regions cannot use Strong.

Consistency is set in three places:

| Where | How | What it can do |
|---|---|---|
| The account default | `az cosmosdb update --default-consistency-level` (or the portal) | any level; the only way to go stronger |
| The SDK client | `CosmosClient(..., consistency_level="Eventual")` | weaker than the account default only |
| One request | `request_options={"consistencyLevel": "ConsistentPrefix"}` on `read_item` | weaker than the account default only |

An override applies to reads. A write follows the account default. So on a Session account, a read with consistent prefix is a
consistent prefix read, and a write is still a Session write. To read the latest committed item from any region on a Session
account, change the account default to Strong. An override in the SDK cannot make a read stronger than the account, the integrated
cache does not give Strong, and a multiple-write account cannot use Strong at all.

In the portal this is the account's **Default consistency** page. The account commands (the lab account has one region, so you read the setting back; you do not feel any lag):

```bash
az cosmosdb show --name "$ACCOUNT" --resource-group "$GROUP" --query consistencyPolicy
az cosmosdb update --name "$ACCOUNT" --resource-group "$GROUP" --default-consistency-level Strong
az cosmosdb update --name "$ACCOUNT" --resource-group "$GROUP" --default-consistency-level BoundedStaleness \
  --max-staleness-prefix 100000 --max-interval 300
az cosmosdb update --name "$ACCOUNT" --resource-group "$GROUP" --default-consistency-level Session
```

The 100,000 and 300 are the multi-region minimums. After you change the default, recreate every SDK client by restarting the
application, so it picks up the new default. Run `az cosmosdb show` after each change, and end on Session, which the other labs expect.

**Measure the price.** At Session, run `python 04-measure-ru.py`. Set the default level to Strong and run it again: the point
read costs about double, the write about the same. Then set the default back to Session.

**The session token.** With Session, every write returns a session token, and the SDK uses it so that your client reads your own
writes. A second node (another client instance, behind a load balancer) has no token, so it must be given one in the request. The
exam calls the object that carries it the request options; in Python it is the `session_token` argument of the call. A session
token belongs to one partition, and when you pass it from one node to another you must not change its contents.

```bash
python 06-consistency.py
```

```text
node A wrote; session token: <token>
node B read node A's write: message-900
relaxed client created with consistency_level='Eventual'; its reads may now be older, its writes still follow Session
relaxed client read: message-900
one read with ConsistentPrefix: message-900
```

### Change feed and the change feed processor

The change feed is a record of the creates and updates in a container, in the order they happened inside one partition key value; between partition key values there is no order. Reading it costs less than
asking again and again which items changed: a periodic scan loads every item again, and a cross-partition `SELECT` searches every
partition again; the change feed continues from where you stopped. Each request to the feed uses RUs too. It has two modes:

| Mode | What you get | Notes |
|---|---|---|
| Latest version (the default) | inserts and updates: the latest state of each item | no deletes; start anywhere, including the beginning |
| All versions and deletes | every change, and deletes | needs continuous backup on the account and a feature turned on; starts only from now or from a continuation token |

A change feed processor has four parts. The **monitored container** is the one that has the data and produces the changes. The
**lease container** stores the state: one lease for each range of the monitored container, holding its checkpoint and the name of
the instance that owns it. The code that runs the processor is the **compute instance**, and the code that handles each batch of
changes is the **delegate**. All the instances of one processor share one lease container and the same processor name, and each
has its own instance name, so the leases are shared out and each instance works on different partitions. One caution when you
write the embedding of a changed item back into the same container: that write is a new change, so it comes round again.

There are three ways to consume the change feed, and which one you can use depends on the language:

| Way | Python | What you get |
|---|---|---|
| The change feed processor library | not available (.NET and Java only) | leases, checkpoints and balancing done for you; you host it, for example as a background program |
| The Azure Functions Azure Cosmos DB trigger | yes | the processor with the leases done for you |
| The pull model | yes, with the SDK | you ask, wait and keep the continuation tokens yourself, and you split the work between workers by feed range |

This section runs the pull model, in the next lab. The Azure Functions trigger is built later in the course, when Azure
Functions is on the table: [Process Cosmos DB change feed events using an Azure Functions trigger](../../M4-event-driven-applications/4B-functions/README.md#process-cosmos-db-change-feed-events-using-an-azure-functions-trigger).

### Read new and updated conversations using the change feed

Run the pull model:

```bash
python 05-change-feed.py
```

It prints how many feed ranges the container has, which is one for each physical partition: with the pull model each range could
go to a different worker, each keeping the continuation token of its own range.

```text
<n> feed range(s), one per physical partition; each one could be read by a different worker
Reading the change feed from the beginning. Ctrl+C to stop.
```

Then it reads the container's change feed from the beginning in the default mode, written out as `mode="LatestVersion"` (one line
per record: the latest version of each), and checks again every 5 seconds, passing the continuation token from the last read so that
it only gets what changed since. In Data Explorer edit a record and save it, add a new one, or run `03-query-update-delete.py` in
another terminal, and the change shows up. Deleting a record does not: the default change feed mode carries inserts and updates,
not deletes. The other mode, `mode="AllVersionsAndDeletes"`, also returns deletes. It needs continuous backup on the account and
can only start from now or from a continuation token, so this lab account does not use it.

Try it step by step while the program runs, and wait for each change to show in the terminal before you make the next one:

1. In Data Explorer, add this item with **New Item** and **Save**. A line with `new` appears.

   ```json
   {
     "id": "message-010",
     "conversationId": "chat-104",
     "role": "user",
     "message": "Can I change my delivery address?",
     "status": "new",
     "createdAt": "2026-03-05T08:30:00Z"
   }
   ```

2. Change its `status` to `answered` and select **Update**. The message appears again.
3. Delete it. Nothing appears.
4. Set the `status` of `message-006` to `answered`. Its line appears, so the program is still listening.

**Announce a delete.** A delete can reach the reader as an update that comes first. Open `conversations` > **Scale & Settings** >
**Settings** > **Time to Live**, choose **On (no default)** and **Save**. Do not choose **On** with a number: that would expire every
message. Then give `message-004` the `"status": "deleted"` and a new property `"ttl": 60`, and select **Update**. The program prints
the change, and after a minute the item is gone. In a real application, the time must be longer than the reader can be down.

**Restart the reader.** Press Ctrl+C, add this item, and start the program again:

```json
{
  "id": "message-011",
  "conversationId": "chat-104",
  "role": "user",
  "message": "Has my parcel been sent?",
  "status": "new",
  "createdAt": "2026-03-05T18:10:00Z"
}
```

Everything comes again from the beginning, with `message-011` among it, because the token was only in the program's memory.

This is the **pull model**: your code asks, waits and keeps the bookmark (the continuation token) itself. It is not the change feed
processor. The change feed processor library is only available for .NET and Java; the Python SDK does not have it. The processor
is the push-style version: it keeps its bookmarks as leases in a separate lease container and shares the work between workers.

## Clean up

```bash
az group delete --name rg-demo-ai200-cosmos --yes --no-wait
```

**Coming back later?** There is nothing to restore by hand: `./start-at.sh container`, `./start-at.sh role` or
`./start-at.sh records` makes the group again, with everything the labs before yours make (the table above).

Cost: a container with provisioned throughput is billed for every hour it exists, whether or not you use it. The free-tier
discount (the first 1000 RU/s and 25 GB, one account per subscription) covers a 400 RU/s container; without it the account
costs money until you delete the group. The scratch databases and `ttl-demo` also bill while they exist, so delete them as
the labs say, or delete the group.
