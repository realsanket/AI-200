# 4C · Azure Database for PostgreSQL

How PostgreSQL stores and searches the knowledge an AI application retrieves. The example is **knowledge retrieval for a RAG application**: support documents with structured metadata (category, language) and a `jsonb` column, then pgvector for search by meaning, metadata filters, a look at query plans, and connection pooling with PgBouncer. A small model call at the end turns the retrieved documents into an answer; the retrieval is the point.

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
| Azure Database for PostgreSQL flexible server | no files: a concept |
| Create a server and connect using Python | README section below, `01-connect.py`, `db.py` |
| Tables, data types, JSONB and indexes | `02-schema.sql`, `02-create-schema.py` |
| Query, insert, update and delete rows | `03-crud.py`, `data/documents.json` |
| pgvector and vector indexes: HNSW and IVFFlat | no files: a concept (the two `CREATE INDEX` statements are in `04-vector-indexes.sql` to read) |
| Store embeddings and execute similarity search | `04-pgvector.py`, `05-store-and-search.py`, `models.py`, `make-fixture.py` |
| RAG: retrieve, then answer | no files: a concept |
| Vector search with metadata filters for RAG | `06-rag.py` |
| Tune pgvector using EXPLAIN ANALYZE, compute, memory and storage | `07-explain.py`, README section below |
| Connection pooling and PgBouncer | no files: a concept |
| Enable connection pooling and measure performance | `08-pooling.py` |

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

Two doors, two failures. If the script stops after ten seconds with a connection error, the firewall does not allow your address (it only allows addresses you list, and a change can take up to five minutes to apply). Add the address with:

```bash
az postgres flexible-server firewall-rule create \
  --resource-group $GROUP --server-name $SERVER --name allow-my-ip \
  --start-ip-address $MY_IP --end-ip-address $MY_IP
```

If the server answers but refuses the login, check `PGUSER`: it must be the Entra user set as administrator, spelled exactly. Entra is the only way in here, and only an Entra administrator can sign in first. In a real application you would create a separate, less powerful database role for the app instead of using the administrator.

### Tables, data types, JSONB and indexes

```bash
python 02-create-schema.py
```

It runs [02-schema.sql](02-schema.sql) and then prints what the server holds: the `documents` table with its columns and data types, and its indexes. The `metadata` column is `jsonb`, which PostgreSQL stores in a binary form that is faster to query than plain `json`. The B-tree index on `(category, language)` serves the filters the RAG lab uses; the GIN index serves questions about what is inside `metadata`.

### Query, insert, update and delete rows

```bash
python 03-crud.py
```

It loads the 15 documents (an insert that updates the row if the id exists, so you can run it again), reads rows with a filter on ordinary columns, and with a `jsonb` containment filter (`metadata @> ...`). Then it inserts, updates and deletes one temporary row, printing what `RETURNING` hands back. Every value goes through a `%s` placeholder; the driver fills it in, so no SQL is built from text.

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

For each sample question, the script retrieves documents that satisfy three conditions at once: the category and language match (the application knows which part of the app the user is in), and the distance is under a threshold. Only those rows go to the model. Look at what it prints:

- Each retrieved document and its distance.
- For the question that has no close document, `Nothing close enough. The model is not called.` A nearest-neighbor query with only `LIMIT` always returns rows, close or not; the threshold is what lets the answer be "nothing found".
- With `CHAT_DEPLOYMENT` set, the model's answer. The system message tells the model to answer only from the documents, to cite their ids, and to say it doesn't know otherwise. Without `CHAT_DEPLOYMENT`, the script prints that prompt.

`MAX_DISTANCE` in the script is a starting point: Microsoft Learn says thresholds for OpenAI embeddings typically fall between 0.3 (strict) and 0.6 (lenient). Read the distances the script prints for your data and move the value.

A filter and an approximate vector index do not always combine the way you expect: with an HNSW or IVFFlat index the filter is applied after the index is scanned, so a selective filter can return fewer rows than `LIMIT`. pgvector 0.8.0 and later can scan more of the index until enough rows pass (`SET hnsw.iterative_scan = strict_order;`).

### Tune pgvector using EXPLAIN ANALYZE, compute, memory and storage

```bash
python 07-explain.py
```

It prints three query plans for the same nearest-neighbor query, from `EXPLAIN (ANALYZE, BUFFERS)`:

1. **No vector index.** A sequential scan and a sort: every row is read and compared.
2. **With an HNSW index** (`m = 16`, `ef_construction = 64`, the defaults). The planner chooses by cost, and on a table this small it may still prefer the sequential scan. This is expected: Learn notes that PostgreSQL might choose a sequential scan for small tables.
3. **Sequential scans switched off for the transaction** (`SET LOCAL enable_seqscan = off`). Now the plan uses the index. Use this to check that the index *can* serve the query, not as a habit.

`ANALYZE` in `EXPLAIN ANALYZE` runs the query for real, so the plan shows actual times beside the planner's estimates. Look for `Seq Scan` or `Index Scan`, the `actual time`, and `Buffers: shared hit` (blocks found in memory) against `read` (blocks fetched from outside PostgreSQL's cache). The index is only used when the query's operator matches its operator class: `vector_cosine_ops` goes with `<=>`.

The script then prints the table and index sizes and four settings. What to do with them:

**Compute.** The tiers are Burstable, General Purpose and Memory Optimized. Burstable is meant for development and testing; the vector labs use General Purpose, which has 4 GiB of memory per vCore (Memory Optimized has more). Changing the number of vCores or the tier restarts the server, so the first queries afterwards are slower: measure after a warm-up. Resize with:

```bash
az postgres flexible-server update --resource-group $GROUP --name $SERVER --tier GeneralPurpose --sku-name Standard_D4ds_v4
```

**Memory.** Vector search is memory-hungry. `shared_buffers` is the cache for table and index blocks; Azure sizes it from the compute tier. `work_mem` is memory for each sort or hash in a query, per operation and per connection, so raise it for a session (`SET work_mem = ...`) rather than for the whole server. `maintenance_work_mem` is the memory for `CREATE INDEX`: an HNSW index builds much faster when its graph fits in it, and PostgreSQL prints a notice when it does not. Change a server-wide value with:

```bash
az postgres flexible-server parameter set --resource-group $GROUP --server-name $SERVER --name maintenance_work_mem --value <value>
```

**Storage.** A vector of 1,536 numbers takes about 6 KB (1,536 × 4 bytes), so the vector column is roughly dimensions × 4 bytes × rows, and an index adds more on top; the script prints the real sizes. Storage can only be increased, never reduced, and the size you provision also sets the I/O capacity. When usage reaches 95 percent the server switches to read-only. Grow it with `az postgres flexible-server update --resource-group $GROUP --name $SERVER --storage-size <GiB>`.

Watch `cpu_percent`, `memory_percent` and `storage_percent` under **Monitoring > Metrics** in the portal. Sustained high CPU, or memory use that keeps climbing, is the sign to scale up (a bigger server) or out (read replicas, caching).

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

PgBouncer's default mode is transaction pooling, which is why the scripts use `autocommit=True` and turn off prepared statements. It also means session settings made with `SET` do not carry over between transactions; use `SET LOCAL` inside a transaction.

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
