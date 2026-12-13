# 4A · Azure Cosmos DB for NoSQL

An AI-powered support chat keeps its conversations in a database. This section stores those conversation records in Azure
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

The partition key is `/conversationId`. `createdAt` is there so the indexing lab has something to sort by.

## Starting state

Nothing exists yet. The account, the database and the container are what the first labs teach, so there is no `setup.sh`.
Everything this section creates goes in one resource group, `rg-demo-ai200-m4-cosmos`.

You need an Azure subscription, the Azure CLI signed in (`az login`) and Python 3.13. Set up Python once, in this folder:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # you fill in COSMOS_ENDPOINT in the lab "Connect from Python with DefaultAzureCredential"
```

## Lectures

| Lecture | Files |
|---|---|
| Cosmos DB: account, database, container and item | no files: a concept |
| Choosing a partition key | no files: a concept |
| Create a Cosmos DB account, database and container | this README, [the first lab](#create-a-cosmos-db-account-database-and-container) |
| Add and query conversation records in Data Explorer | this README, [data/conversations.json](data/conversations.json) |
| Connect from Python with DefaultAzureCredential | [01-connect.py](01-connect.py), [.env.example](.env.example), [requirements.txt](requirements.txt) |
| Create and read conversation records | [02-create-read.py](02-create-read.py) |
| Query, update and delete records | [03-query-update-delete.py](03-query-update-delete.py) |
| Request units and query costs | no files: a concept |
| Indexing policies | no files: a concept |
| Measure composite index performance using RUs | [04-measure-ru.py](04-measure-ru.py), [indexing-policy.json](indexing-policy.json) |
| Cosmos DB consistency levels | no files: a concept |
| Change feed and the change feed processor | no files: a concept (the note under the last lab says what Python can and cannot do) |
| React to new or updated conversations | [05-change-feed.py](05-change-feed.py) |

### Create a Cosmos DB account, database and container

In the portal:

1. **Create a resource**, then **Azure Cosmos DB**, then **Azure Cosmos DB for NoSQL**, then **Create**.
2. On **Basics**: your subscription, the resource group `rg-demo-ai200-m4-cosmos` (create it here), an account name, a
   location, and **Capacity mode: Provisioned throughput**. The account name is lowercase letters, numbers and hyphens, and it
   has to be unique across Azure, because it becomes your endpoint (`https://<account-name>.documents.azure.com`).
3. **Apply Azure Cosmos DB free tier discount**: choose **Apply** if the option is there. You get the first 1000 RU/s and 25 GB free, and only one
   account per subscription can have it. It can only be chosen when the account is created.
4. **Review + create**, **Create**, wait for the deployment, then **Go to resource**.
5. Open **Data Explorer**, then **New Container**: create a new database `support` (leave "Share throughput across containers"
   unchecked), container id `conversations`, **partition key** `/conversationId`, manual throughput 400 RU/s.

The same thing with the CLI:

```bash
GROUP=rg-demo-ai200-m4-cosmos
LOCATION=eastus2
ACCOUNT=cosmos-support-$RANDOM

az group create --name "$GROUP" --location "$LOCATION"

az cosmosdb create --name "$ACCOUNT" --resource-group "$GROUP" \
  --locations regionName="$LOCATION" failoverPriority=0
# Add  --enable-free-tier true  to the command above if your subscription has no free-tier account yet.

az cosmosdb sql database create --account-name "$ACCOUNT" --resource-group "$GROUP" --name support

az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name conversations --partition-key-path /conversationId --throughput 400
```

The partition key cannot be changed after the container exists. A different key means a new container and moving the data.
Names cannot be renamed either.

### Add and query conversation records in Data Explorer

Data Explorer is the web page inside the account that views and edits items. No role is needed here: while key-based
authentication is on, Data Explorer uses the account key.

1. In **Data Explorer**, expand `support`, then `conversations`, then **Items**.
2. **New Item**. Paste one record from [data/conversations.json](data/conversations.json) (one `{ ... }` object, not the whole
   array) and **Save**. Add two or three more.
3. **New SQL Query** and run:

   ```sql
   SELECT * FROM c WHERE c.conversationId = "chat-101"
   ```

4. **Query Stats** shows the request charge of the query you just ran. Run it twice: the same query on the same data costs the
   same both times.

Data Explorer cannot do a point read; a query that filters on the id and the partition key is still a query. The Python
lab shows the difference.

### Connect from Python with DefaultAzureCredential

The Python scripts sign in with Microsoft Entra, so there is no key and no connection string anywhere in this folder. Cosmos DB
has its own data roles, separate from the Azure roles. Give yourself the built-in **Cosmos DB Built-in Data Contributor**
role (it can read and write items, run queries and read the change feed):

```bash
az cosmosdb sql role assignment create \
  --resource-group "$GROUP" --account-name "$ACCOUNT" \
  --role-definition-id 00000000-0000-0000-0000-000000000002 \
  --principal-id "$(az ad signed-in-user show --query id --output tsv)" \
  --scope "/"
```

`--scope "/"` is the whole account; a narrower scope is `/dbs/support/colls/conversations`. (`$GROUP` and `$ACCOUNT` are the
variables from the first lab.) Azure's management roles, such as Cosmos DB Operator, manage the account, not the data in it:
reading items needs a Cosmos DB data role. When the code runs in Azure, give the same role to the app's managed identity (use its
principal id in `--principal-id`).

Then fill in `.env`:

```bash
az cosmosdb show --name "$ACCOUNT" --resource-group "$GROUP" --query documentEndpoint --output tsv
```

Put that value in `COSMOS_ENDPOINT`, and run:

```bash
python 01-connect.py
```

```text
Connected to https://<your-account-name>.documents.azure.com:443/
Databases: ['support']
Container: conversations | partition key: ['/conversationId']
```

The scripts only read and write items. They never create a database or a container, because with a data role alone Cosmos DB
refuses that (a 403 with substatus 5300). The account, the database and the container are made with the portal or the CLI, as
above.

### Create and read conversation records

```bash
python 02-create-read.py
```

It creates the eight records of [data/conversations.json](data/conversations.json). Run it a second time and every `create_item`
answers 409, because the id already exists in that partition. Then it does a point read: `read_item` with the id and the
partition key value (`chat-101`, not the property name). It prints the properties Cosmos DB added to the item (`_etag`, `_ts`
and others), and shows a 404 for an id that does not exist.

### Query, update and delete records

```bash
python 03-query-update-delete.py
```

- A parameterized query inside one partition (`partition_key="chat-101"`), then one across all partitions
  (`enable_cross_partition_query=True`).
- `replace_item` with the item's `_etag`: it succeeds, and the same call with an old `_etag` is refused with 412.
- `patch_item` changes one property without sending the whole item.
- `delete_item` takes the id and the partition key value, like a point read. A second run says the record is already gone.

### Measure composite index performance using RUs

[04-measure-ru.py](04-measure-ru.py) prints the request charge (RUs) of a point read and of two queries that return the same
items, read from the `x-ms-request-charge` response header:

| | Query | With the default index |
|---|---|---|
| A | `WHERE c.status = @status ORDER BY c.createdAt` | works |
| B | `WHERE c.status = @status ORDER BY c.status, c.createdAt` | a two-property `ORDER BY` needs a composite index |

With eight records the charges are tiny. Add more first, then take the "before" measurement:

```bash
python 04-measure-ru.py --seed 500
```

```text
added 500 records
point read   : <n.nn> RU
query A      : <n> items, <n.nn> RU
query B      : refused (<status>) <message from Cosmos DB>
```

Now add the composite index. [indexing-policy.json](indexing-policy.json) is the default policy plus one composite index, `status`
ascending then `createdAt` ascending. Changing a container is a control-plane operation, so it is done with the CLI (the Python
data role is refused):

```bash
az cosmosdb sql container update --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name conversations --idx @indexing-policy.json
```

The new index is built in the background and uses RUs. Queries only use it when the build has finished, so if query B is still
refused, wait a little and run the script again:

```bash
python 04-measure-ru.py
```

```text
point read   : <n.nn> RU
query A      : <n> items, <n.nn> RU
query B      : <n> items, <n.nn> RU
```

Compare the two charges: the same items, read through the range index (A) and through the composite index (B). A composite index
makes some queries cheaper or possible, and every extra index makes writes cost a little more. The size of the difference depends
on your data; it is whatever your own run prints. Remove the index later by editing the policy; removing takes effect at once,
adding does not.

### React to new or updated conversations

```bash
python 05-change-feed.py
```

It reads the container's change feed from the beginning (one line per record: the latest version of each), then checks again
every 5 seconds, passing the continuation token from the last read so that it only gets what changed since. In Data Explorer
edit a record and save it, add a new one, or run `03-query-update-delete.py` in another terminal, and the change shows up.
Deleting a record does not: the default change feed mode carries inserts and updates, not deletes.

This is the **pull model**: your code asks, waits and keeps the bookmark (the continuation token) itself. It is not the change feed
processor. The change feed processor library is only available for .NET and Java; the Python SDK does not have it. The processor
is the push-style version: it keeps its bookmarks as leases in a separate lease container and shares the work between workers.
From Python you get that behavior with the Azure Functions Azure Cosmos DB trigger, which uses the change feed processor for you.
That is a concept here: Azure Functions has its own section later in the course.

## Clean up

```bash
az group delete --name rg-demo-ai200-m4-cosmos --yes --no-wait
```

Cost: a container with provisioned throughput is billed for every hour it exists, whether or not you use it. The free-tier
discount (the first 1000 RU/s and 25 GB, one account per subscription) covers a 400 RU/s container; without it the account
costs money until you delete the group.
