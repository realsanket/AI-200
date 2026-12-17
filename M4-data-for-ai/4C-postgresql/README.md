# 4C · Azure Database for PostgreSQL

How PostgreSQL stores and searches the knowledge an AI application retrieves. The example is **knowledge retrieval for a RAG application**: support documents with structured metadata (category, language) and a `jsonb` column, then pgvector for search by meaning, metadata filters, a look at query plans, and connection pooling with PgBouncer. A small model call at the end turns the retrieved documents into an answer; the retrieval is the point.

![What you build in this section: a PostgreSQL server with a documents table and its indexes, loaded from a JSON file and filled with embeddings from Azure OpenAI](images/what-you-build.png)

Sample data, in [data/documents.json](data/documents.json):

| id | title | category | language |
|---|---|---|---|
| 1 | Password reset | Security | en |
| 2 | Download invoice | Billing | en |
| 3 | Cancel subscription | Billing | en |

The file holds 15 documents in all, including three in Spanish. The questions the scripts ask are in [data/questions.json](data/questions.json).

## Starting state

Before the first lab you need:

- Python 3.13 and the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli), signed in with `az login`.
- Optionally, **models**: an Azure OpenAI resource with an embedding deployment and a chat deployment. `setup.sh` makes them, because embeddings are taught in their own section and this section only calls them. It also gives your user the `Cognitive Services OpenAI User` role and writes `.env`:

  ```bash
  ./setup.sh
  ```

- Without models, the scripts read [data/embeddings.json](data/embeddings.json), the embeddings of the documents and questions, instead of calling a deployment. `06-rag.py` then prints the prompt it would send instead of an answer. `make-fixture.py` writes that file from your own deployment.

The PostgreSQL server is **not** part of the setup. You create it in the first lab.

Install the packages once:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Lectures

| Lecture | Files |
|---|---|
| Azure Database for PostgreSQL flexible server | no files: a concept (the tiers are in the tuning section below) |
| Create a server and connect using Python | README section below, `01-connect.py`, `db.py`, `.env.example` |
| Tables, data types, JSONB and indexes | `02-schema.sql`, `02-indexes.sql`, `02-create-schema.py`, `data/documents.json` |
| Query, insert, update and delete rows | `03-crud.py`, `data/documents.json` |
| pgvector and vector indexes: HNSW and IVFFlat | no files: a concept (the two `CREATE INDEX` statements are in `04-vector-indexes.sql` to read) |
| Store embeddings and execute similarity search | `04-pgvector.py`, `05-store-and-search.py`, `models.py`, `make-fixture.py`, `data/embeddings.json` |
| RAG: retrieve, then answer | no files: a concept (the retrieval half is `06-rag.py`) |
| Vector search with metadata filters for RAG | `06-rag.py`, `data/questions.json` |
| Tune pgvector using EXPLAIN ANALYZE, compute, memory and storage | `07-explain.py`, README section below |
| Connection pooling and PgBouncer | no files: a concept (the pool-mode table is in the section below) |
| Enable connection pooling and measure performance | `08-pooling.py`, `requirements.txt` (`psycopg-pool`) |

### Create a server and connect using Python

Sign in and name things. The server name becomes part of its address, so it must be unique:

```bash
GROUP=rg-demo-ai200-m4-postgres
LOCATION=eastus2
SERVER=pg-ai200-$RANDOM$RANDOM
az group create --name $GROUP --location $LOCATION
```

You are the server's Microsoft Entra administrator, and your public IP address is the only address its firewall allows:

```bash
ME_ID=$(az ad signed-in-user show --query id --output tsv)
ME_NAME=$(az ad signed-in-user show --query userPrincipalName --output tsv)
MY_IP=$(curl -s https://api.ipify.org)   # any service that shows your public IPv4 address works
```

Create the server. It uses General Purpose, because the PgBouncer lab needs it (PgBouncer is not available on Burstable). Sign-in is Microsoft Entra only, so there is no password to keep:

```bash
az postgres flexible-server create \
  --resource-group $GROUP --name $SERVER --location $LOCATION \
  --tier GeneralPurpose --sku-name Standard_D2ds_v4 --storage-size 32 \
  --microsoft-entra-auth Enabled --password-auth Disabled \
  --admin-object-id $ME_ID --admin-display-name $ME_NAME --admin-type User \
  --public-access $MY_IP --yes
```

Creating the server takes several minutes. The connectivity method (public access, here) cannot be changed after the server is created.

The server's address is `<server-name>.postgres.database.azure.com`. Write the settings the scripts read into `.env`:

```bash
cat >> .env <<EOF
PGHOST=$SERVER.postgres.database.azure.com
PGDATABASE=postgres
PGUSER=$ME_NAME
EOF
```

Run the connection script:

```bash
python 01-connect.py
```

It asks Microsoft Entra for a token, passes the token as the password, and prints the server's version, whether the connection is encrypted, and the `postgres` database. The token is never printed, only its length: it is short-lived, so each script asks for a new one.

Two doors, two failures. If the script times out, check the hostname, network path and current public IP against the firewall rules. A firewall change can take several minutes to apply. Only if your authorized lab IP is not already allowed, add that address with:

```bash
az postgres flexible-server firewall-rule create \
  --resource-group $GROUP --server-name $SERVER --name allow-my-ip \
  --start-ip-address $MY_IP --end-ip-address $MY_IP
```

If the server answers but refuses the login, check `PGUSER`: it must be the Entra user set as administrator, spelled exactly. Entra is the only way in here, and only an Entra administrator can sign in first. In a real application you would create a separate, less powerful database role for the app instead of using the administrator.

**Managed identity.** An API that runs on Azure (a container app, App Service, AKS) should not keep a password or a secret in an environment variable. Give it a managed identity, and let that identity sign in the way you did. The code does not change: `DefaultAzureCredential` tries the identity of the place it runs, a managed identity in Azure and your `az login` on your laptop, and the token is the password, exactly as `db.py` does. What changes is the database side. As the Entra administrator, connected to the `postgres` database, create a role for the identity, using the identity's name, and give it only what it needs:

```sql
SELECT * FROM pgaadauth_create_principal('<identity name>', false, false);
GRANT SELECT ON TABLE documents TO "<identity name>";
```

The first `false` says the role is not an administrator, the second that it does not have to sign in with multifactor authentication. The application then connects with `PGUSER` set to the identity's name and no password at all.

### Tables, data types, JSONB and indexes

```bash
python 02-create-schema.py
```

It does three things in order, and prints a line for each:

1. Runs [02-schema.sql](02-schema.sql): the `documents` table only. Each column has the type that fits what it holds: `integer`, `text`, `jsonb` for `metadata`, and `timestamptz` for `created_at`. A typed timestamp, not a string, is what lets `created_at >= now() - interval '1 day'` compare dates correctly and use a date index; a text column compares character by character and would accept any spelling of a date. `jsonb` is stored in a binary form that is faster to query than plain `json`.
2. Bulk loads the 15 documents from [data/documents.json](data/documents.json) with `COPY`, one stream of rows instead of one `INSERT` for each. The table has no secondary index yet, so the load has nothing to maintain while it runs.
3. Runs [02-indexes.sql](02-indexes.sql), after the load: a B-tree on `(category, language)`, which serves the filters the RAG lab uses; a GIN index on `metadata`, which serves questions about what is inside it; and a B-tree on `created_at` for date ranges. Then it prints the columns, with their data types, and the indexes.

The same order is the order to follow for a real table, and the one the vector lab uses: **define the schema, load the data, build the indexes, then search.** A vector index is built the same way, after the load, in [the RAG lab](#vector-search-with-metadata-filters-for-rag).

### Query, insert, update and delete rows

```bash
python 03-crud.py
```

It writes the 15 documents again (an insert that updates the row if the id exists, so you can run it as often as you like), reads rows with a filter on ordinary columns, and with a `jsonb` containment filter (`metadata @> ...`). Then it inserts, updates and deletes one temporary row, printing what `RETURNING` hands back. Every value goes through a `%s` placeholder; the driver fills it in, so no SQL is built from text.

**Bound parameters.** Look at the two lines it prints for the same user input, `Password reset' OR '1'='1`:

```text
f-string: 15 rows | parameterized: 0 rows
```

An API that builds its SQL with an f-string, `f"... WHERE title = '{user_input}'"`, lets the quote in the input end the string, and `OR '1'='1'` becomes part of the query, so the filter matches every row. Escaping quotation marks by hand is not a safe fix. The fix has three parts, and they are the three things to say about any query that takes user input:

1. **Use a parameterized query.** The SQL text is fixed, with a `%s` where the value goes.
2. **Pass the input as an argument.** The value is never joined into the text. The driver sends it separately, so the database treats it as data, never as SQL.
3. **Supply the parameters as a tuple to `execute`.** `conn.execute("... WHERE id = %s", (doc_id,))`. A tuple of one value needs the comma after it: `(doc_id,)` is a tuple, `(doc_id)` is only the value in brackets, and the driver rejects it.

The script also counts the documents created in the last day, with `created_at >= now() - interval '1 day'`: a range comparison on the typed `timestamptz` column.

### Store embeddings and execute similarity search

pgvector is an extension. On Azure you first allow it on the server, then create it in each database that needs it:

```bash
az postgres flexible-server parameter set \
  --resource-group $GROUP --server-name $SERVER \
  --name azure.extensions --value vector
```

The value is a comma-separated list, so if you allowed other extensions, list them all. In the portal the same setting is under **Settings > Parameters**, and saving it there launches a short deployment. Then:

```bash
python 04-pgvector.py
```

It prints `azure.extensions`, runs `CREATE EXTENSION IF NOT EXISTS vector`, and adds an `embedding` column of type `vector(n)`. The number must equal the size of your embedding model's output (1,536 for `text-embedding-3-small`), so the script asks the model once and uses the answer. If the extension is not allowed yet, the script stops with the server's own message.

Now store an embedding with each document and search:

```bash
python 05-store-and-search.py
```

It embeds each document's title and content and saves the vector in the same row. Then it embeds the first question and prints the three nearest documents with their distance. The operator is `<=>`, cosine distance: **smaller means closer**. With no vector index, this is an exact search that compares every row.

Ask your own question (this needs `EMBEDDING_DEPLOYMENT`, because only the sample questions are in `data/embeddings.json`):

```bash
python 05-store-and-search.py "How do I change my card?"
```

**Where the embeddings come from.** With `EMBEDDING_DEPLOYMENT` and `AZURE_OPENAI_ENDPOINT` in `.env`, `models.py` calls your deployment, signed in with Microsoft Entra: an `OpenAI` client pointed at `<endpoint>/openai/v1/` with a bearer token for `https://ai.azure.com/.default`, and your deployment name as the model. Without them, it reads `data/embeddings.json`. To write that file from your own deployment:

```bash
python make-fixture.py
```

### Vector search with metadata filters for RAG

```bash
python 06-rag.py
```

First it builds the HNSW index, now that the documents and their embeddings are in the table (an index built after the load is faster than one the load has to keep up to date). Then, for each sample question, it retrieves documents that satisfy three conditions at once: the category and language match (the application knows which part of the app the user is in), and the distance is under a threshold. Only those rows go to the model. Look at what it prints:

- Each retrieved document and its distance.
- For the question that has no close document, `Nothing close enough. The model is not called.` A nearest-neighbor query with only `LIMIT` always returns rows, close or not; the threshold is what lets the answer be "nothing found".
- With `CHAT_DEPLOYMENT` set, the model's answer. The system message tells the model to answer only from the documents, to cite their ids, and to say it doesn't know otherwise. Without `CHAT_DEPLOYMENT`, the script prints that prompt.

The shape of the query is the pattern to know: **an equality filter for the rows that are eligible, then rank by distance and keep the top few**:

```sql
SELECT id, title FROM documents
WHERE category = 'Billing'
ORDER BY embedding <=> $1::vector
LIMIT 5;
```

`WHERE category = 'Billing'` matches exactly the rows you mean, where `LIKE 'bil%'` also matches names you did not mean. `ORDER BY embedding <=> ...` ranks by cosine distance, smallest first, so `LIMIT 5` keeps the five most similar. `ORDER BY created_at DESC LIMIT 5` would return the five newest documents, whatever they say.

`MAX_DISTANCE` in the script is a starting point: Microsoft Learn says thresholds for OpenAI embeddings typically fall between 0.3 (strict) and 0.6 (lenient). Read the distances the script prints for your data and move the value.

A filter and an approximate vector index do not always combine the way you expect: with an HNSW or IVFFlat index the filter is applied after the index is scanned, so a selective filter can return fewer rows than `LIMIT`. pgvector 0.8.0 and later can scan more of the index until enough rows pass (`SET hnsw.iterative_scan = strict_order;`).

### Tune pgvector using EXPLAIN ANALYZE, compute, memory and storage

```bash
python 07-explain.py
```

It prints four query plans, from `EXPLAIN (ANALYZE, BUFFERS)`, then measures:

1. **No vector index.** A sequential scan and a sort: every row is read and compared.
2. **With an HNSW index** (`m = 16`, `ef_construction = 64`, the defaults). The planner chooses by cost, and on a table this small it may still prefer the sequential scan. This is expected: Learn notes that PostgreSQL might choose a sequential scan for small tables.
3. **Sequential scans switched off for the transaction** (`SET LOCAL enable_seqscan = off`). Now the plan uses the index. Use this to check that the index *can* serve the query, not as a habit.
4. **A metadata filter before the ranking** (`WHERE category = 'Security' AND language = 'en'`), and then the filter alone. The plan names the index it used. When a query filters by department or category *and* ranks by distance, and CPU is high because PostgreSQL scans many rows to find the ones that match, a **B-tree index on the columns the filter uses** can help the planner narrow the rows first, so fewer distance calculations run. Verify the actual access path; an approximate vector-index scan may apply the metadata filter after candidate retrieval. The B-tree is from [02-indexes.sql](02-indexes.sql). It is not a vector index and does not speed up the distance itself; and it is not a longer `statement_timeout` (that only lets a slow query run longer), nor storing the embedding as `json` or `text` (no vector operators work on it), nor more dimensions (every distance costs more).

`ANALYZE` in `EXPLAIN ANALYZE` runs the query for real, so the plan shows actual times beside the planner's estimates. Look for `Seq Scan` or `Index Scan`, the `actual time`, and `Buffers: shared hit` (blocks found in memory) against `read` (blocks fetched from outside PostgreSQL's cache). The index is only used when the query's operator matches its operator class: `vector_cosine_ops` goes with `<=>`.

Then the script prints the table and index sizes, four settings, the **cache hit ratio** (the share of requested blocks that PostgreSQL found in shared buffers; blocks read into those buffers may already be in the OS cache, so these are not physical disk counts. The `pg_stat_database` counters cover the whole database), and the **P50, P95 and P99 latency** of the same query repeated `RUNS` times (50 by default; `RUNS=200 python 07-explain.py` for more). P95 is the time that 95 out of 100 runs beat; P99 is the slow tail. A table of 15 rows fits in memory whatever the settings, so on this lab the numbers show how to measure; they do not show a memory problem.

**Compute.** The tiers are Burstable, General Purpose and Memory Optimized. Burstable is meant for development and testing; the vector labs use General Purpose, which has 4 GiB of memory per vCore. Memory Optimized has 6.75 to 9.5 GiB per vCore, which is the tier to choose when a vector index has to stay in memory. More vCores add CPU for the distance calculations; more memory per vCore keeps more of the index in memory. They answer different problems: a higher vCore count alone does not guarantee a latency target, so measure after the change. Changing the number of vCores or the tier restarts the server, so the first queries afterwards are slower: measure after a warm-up. See which sizes your region offers, then resize:

```bash
az postgres flexible-server list-skus --location $LOCATION --output table
az postgres flexible-server update --resource-group $GROUP --name $SERVER --tier MemoryOptimized --sku-name Standard_E2ds_v4
```

The first server in this lab is `Standard_D2ds_v4`: 2 vCores and 8 GiB. `Standard_E2ds_v4` is also 2 vCores, with 16 GiB: twice the memory per vCore for the same number of vCores. Use a name from your region's list if `Standard_E2ds_v4` is not in it.

**Memory.** Vector search is memory-hungry. `shared_buffers` is the PostgreSQL cache for table and index blocks. If evidence points to index cache pressure and the server has sufficient memory, consider tuning it alongside the tier and other memory needs. Operating-system caching also matters; do not assume the whole index must fit in shared buffers. Azure sets it when the server is created (a quarter of the memory by default: the memory in GiB times 32,768 blocks of 8 kB), and a later resize does not recalculate it, so check it after you add memory. It is a static parameter, so a change takes effect after a restart:

```bash
az postgres flexible-server parameter show --resource-group $GROUP --server-name $SERVER --name shared_buffers
az postgres flexible-server parameter set --resource-group $GROUP --server-name $SERVER --name shared_buffers --value <blocks of 8 kB>
az postgres flexible-server restart --resource-group $GROUP --name $SERVER
```

For a server with 16 GiB, the default is 16 times 32,768, which is 524,288 blocks. Do not reach for `max_connections` here: more connections do not make a query faster, and each one takes memory of its own. `work_mem` is memory for each sort or hash in a query, per operation and per connection, so raise it for a session (`SET work_mem = ...`) rather than for the whole server. `maintenance_work_mem` is the memory for `CREATE INDEX`: an HNSW index builds much faster when its graph fits in it, and PostgreSQL prints a notice when it does not. Change a server-wide value with:

```bash
az postgres flexible-server parameter set --resource-group $GROUP --server-name $SERVER --name maintenance_work_mem --value <value>
```

**Storage.** A vector of 1,536 numbers takes about 6 KB (1,536 × 4 bytes), so the vector column is roughly dimensions × 4 bytes × rows, and an index adds more on top; the script prints the real sizes. Storage can only be increased, never reduced, and the size you provision also sets the I/O capacity. When usage reaches 95 percent the server switches to read-only. Grow it with `az postgres flexible-server update --resource-group $GROUP --name $SERVER --storage-size <GiB>`, or let the server grow it for you, which is the setting for an application that keeps ingesting new embeddings:

```bash
az postgres flexible-server update --resource-group $GROUP --name $SERVER --storage-auto-grow Enabled
```

Auto-grow is off by default. Backup retention is a different setting: it decides how long backups are kept, and adds no room for new data.

Watch `cpu_percent`, `memory_percent` and `storage_percent` under **Monitoring > Metrics** in the portal. Sustained high CPU, or memory use that keeps climbing, is the sign to scale up (a bigger server) or out (read replicas, caching).

#### When P95 rises at peak and the cache hit ratio drops

Suppose the system has millions of embeddings, P95 latency rises at peak hours, and the cache hit ratio falls: one possible explanation is pressure on the vector index's working set. Compare the plans, buffer behavior and memory metrics before concluding that physical storage reads caused the latency. The order to work in is the order that makes the result believable:

1. **Baseline.** Before the peak, run the fixed workload and keep the numbers: `python 07-explain.py` prints the plan (`EXPLAIN ANALYZE`), P95 and P99 and the cache hit ratio for the same query.
2. **Compare at peak.** Run it again during the peak, and look at `memory_percent` in **Metrics** and the cache hit ratio. A lower hit ratio and a higher P95 than the baseline point to memory.
3. **Add memory per vCore.** Move to the Memory Optimized tier (the `update` command above), then check `shared_buffers` and raise it so the new memory is used.
4. **Rerun the same benchmark** and compare P95 and P99 with the baseline. The same workload is what makes the comparison meaningful; P99 shows whether the slow tail shrank too.

What not to do: increase the embedding dimensions (the vectors and the index get larger, which makes memory pressure worse), turn autovacuum off (it keeps the table healthy and has nothing to do with this problem), or raise `max_connections` (more connections take more memory, and the problem here is not the number of connections).

### Enable connection pooling and measure performance

PgBouncer is built into the server, runs on port **6432** and uses the same host name. It needs General Purpose or Memory Optimized, which is why the server was created that way. Read the parameter, and enable it if it is off:

```bash
az postgres flexible-server parameter show --resource-group $GROUP --server-name $SERVER --name pgbouncer.enabled --query value --output tsv
az postgres flexible-server parameter set --resource-group $GROUP --server-name $SERVER --name pgbouncer.enabled --value true
```

No restart is needed. Then run the comparison:

```bash
python 08-pooling.py
```

The script uses one token and runs the same two measurements twice, first on port 5432 (straight to PostgreSQL) and then on port 6432 (through PgBouncer). **Only the port changes.**

1. Opens, uses and closes a connection `CLIENTS` times (50 by default) and prints the total and per-connection time.
2. Holds `CLIENTS` connected but idle clients and asks PostgreSQL how many server connections exist for your user. Directly, every client is a server process. Through PgBouncer the server connection is only lent for the length of a transaction, so far fewer stay open.

Then it runs a third measurement, a pool inside the application, through PgBouncer. `psycopg_pool.ConnectionPool` opens a few connections once (`min_size=2`, never more than `max_size=10`), and `CLIENTS` threads borrow one with `pool.connection()` for the length of a `with` block and hand it back. The script prints how many pooled connections served all those requests (never more than `max_size`), and the server's `max_connections`.

#### Which pool mode

The two layers do different jobs: the pool in your application keeps its own connections open and reuses them, and PgBouncer sits between the application and the server and lends server connections to many clients. The pool mode is PgBouncer's setting for *when* a server connection goes back to be lent again:

| Mode | A server connection is returned | Good for |
|---|---|---|
| `session` | when the client disconnects | applications that rely on session state; the least reuse |
| `transaction` | at the end of each transaction | stateless, high-concurrency API traffic: the most reuse that keeps transactions intact. This is the default |
| `statement` | after every statement | the highest reuse, but a transaction cannot span several statements and prepared statements do not work, so it rarely fits |

Transaction mode is why the scripts use `autocommit=True` and turn off prepared statements. It also means session settings made with `SET` do not carry over between transactions; use `SET LOCAL` inside a transaction, and keep transactions short, because a long one holds its server connection the whole time. Compute scaling, autovacuum and longer timeouts are not pooling: none of them reduces how many connections the application opens.

Read the mode, then change it and run the first measurement again to see what it does (the parameter is dynamic, so no restart is needed):

```bash
az postgres flexible-server parameter show --resource-group $GROUP --server-name $SERVER --name pgbouncer.pool_mode --query value --output tsv
az postgres flexible-server parameter set --resource-group $GROUP --server-name $SERVER --name pgbouncer.pool_mode --value session
CLIENTS=10 python 08-pooling.py
az postgres flexible-server parameter set --resource-group $GROUP --server-name $SERVER --name pgbouncer.pool_mode --value transaction
```

In `session` mode each idle client keeps its own server connection for as long as it stays connected, so the count through port 6432 follows the number of clients, as it does on port 5432. `CLIENTS=10` keeps the run small, because `pgbouncer.default_pool_size` is 50 by default. Put the mode back to `transaction` when you finish.

#### The connection budget

The pool's `max_size` is a limit that protects the database: when traffic spikes, requests wait for a connection instead of opening hundreds. Do not leave it unlimited, and do not size it by itself. The server has a budget of connections, the `max_connections` the script prints, and every replica of the API has its own pool. The sum has to fit:

```text
replicas x pool max_size  <  the server's connection budget
```

So 5 replicas with `max_size=10` can open up to 50 client connections; if the app scales to 20 replicas, that is up to 200. Direct connections would demand that many backends; through PgBouncer, count and bound its server-side pools as well. Leave capacity for administrative and other workloads. Raising `max_connections` is the wrong first move: it lets more connections compete for the same CPU and memory and can make the server slower. A pool library, a bounded pool size and, when there are many clients, PgBouncer in front are the right ones. A retry with exponential backoff helps with transient failures, and asynchronous queries help throughput, but neither limits connections. Read replicas scale reads, and `shared_buffers` is memory: neither is connection pooling.

To chart PgBouncer's own numbers (active, waiting and idle connections), turn on its metrics and open **Monitoring > Metrics** in the portal. Metrics arrive once a minute:

```bash
az postgres flexible-server parameter set --resource-group $GROUP --server-name $SERVER --name metrics.pgbouncer_diagnostics --value on
```

## Clean up

Delete everything this section created, the server and the models:

```bash
az group delete --name rg-demo-ai200-m4-postgres --yes --no-wait
```

Cost: a PostgreSQL flexible server bills for its compute and storage for as long as it exists, even when nothing uses it; General Purpose costs more than Burstable. The Azure OpenAI deployments bill per token used. Delete the group when you finish.
