# 3D · Azure Managed Redis

How Redis makes the shopping assistant of our made-up online shop SketchCart faster. The example is **faster AI answers with a semantic cache**: Redis as a cache in front of a slow call, as a vector database that finds items by meaning, and finally as a cache that reuses an answer when a new question means almost the same as one it has already answered.

![What you build in this section: an Azure Managed Redis cache with a cache-aside key, vector-indexed hashes and a semantic cache, with embeddings from Azure OpenAI](images/what-you-build.png)

This is **Azure Managed Redis**, not Azure Cache for Redis: it listens on port 10000 (Azure Cache for Redis uses 6380) and is managed with `az redisenterprise`. The Redis commands and the Python code are the same for both; what differs is how you create and size the cache, the port, and the module list.

## Starting state

Before the first lab you need:

- Python 3.13 and the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli), signed in with `az login`.
- Optionally, an **embedding model**: an Azure OpenAI resource with an embedding deployment. `setup.sh` makes it, because embeddings are taught in their own section and this section only calls them. It also gives your user the `Cognitive Services OpenAI User` role and writes `.env`:

  ```bash
  ./setup.sh
  ```

- The repository holds no saved embeddings. `data/embeddings.json` exists only after `make-fixture.py` has run with a deployment of your own; with that file the scripts can run later without the model. Without a model at all, follow the two labs that need embeddings (vector search and the semantic cache) by watching.

The Redis cache is **not** part of the setup. You create it in the first lab.

Install the packages once:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Lectures

| Lecture | Files |
|---|---|
| Overview: Azure Managed Redis | no files: a concept |
| Understanding Redis and application caching | no files: a concept |
| Create Azure Managed Redis and connect using Python | README section below, `01-connect.py`, `connection.py`, `.env.example`, `setup.sh` |
| Understanding and using Redis data types | `02-data-types.py` |
| Cache expiration, eviction and invalidation | no files: a concept (the [expiry and eviction notes](#expiration-eviction-and-invalidation-the-notes-behind-the-lab) below, and the `03-cache-aside.py` lab) |
| Implement the cache-aside pattern with TTL and invalidation | `03-cache-aside.py`, `data/documents.json` |
| Redis vector indexing and similarity search | `04-vector-index.py`, `models.py`, `make-fixture.py`, `data/questions.json` |
| Build a semantic cache for AI responses | `05-semantic-cache.py`, `data/questions.json` |

**Starting later in the section?** Every lab after the first starts from the same place: a cache that you may use, and its name in `.env`.
`./start-at.sh cache` makes it, with the same commands as the first lab; then run `source .env`.

### Create Azure Managed Redis and connect using Python

Two choices are made when the cache is created and **cannot be changed afterwards**, so make them now for everything in this section:

- **Modules.** Vector search is a Redis module, RediSearch. With Redis 7.4, the default version, you can only add modules when you create the cache. (Version 8.2, in preview, already includes them.)
- **Clustering policy.** An Azure Managed Redis cache can split its data into shards inside, and a small cache may have only one. The Enterprise policy puts one endpoint in front of them, so a plain `redis.Redis` client works. The CLI's default is the OSS policy, where the client must speak the Redis Cluster API (`redis.cluster.RedisCluster`), and **RediSearch is not supported with the OSS policy**. A third policy, non-clustered (in preview, for caches up to 25 GB), does not split the data and supports RediSearch too.

Name things. The cache name becomes part of its address, so it must be unique in the region:

```bash
GROUP=rg-demo-ai200-redis
LOCATION=eastus2
CACHE=redis-sketchcart-$RANDOM$RANDOM
az group create --name $GROUP --location $LOCATION
```

Create the cache. Microsoft Entra is the way in: access keys are turned off, so there is no key to keep.

```bash
az redisenterprise create \
  --name $CACHE --resource-group $GROUP --location $LOCATION \
  --sku Balanced_B3 \
  --clustering-policy EnterpriseCluster --modules name=RediSearch \
  --access-keys-auth Disabled --public-network-access Enabled
```

In the portal: **Create a resource** > **Azure Managed Redis**. Choose the resource group, the name, the region and **Balanced B3**; on
**Networking** the public endpoint; on **Advanced** the module **RediSearch** and the clustering policy **Enterprise**, and leave access keys
off.

Creating the cache takes several minutes. It also creates a database named `default`. RediSearch is available on the Memory Optimized, Balanced and Compute Optimized tiers, not on Flash Optimized. The smallest sizes (B0 and B1) may not have access to every feature, which is why this lab starts at B3.

Being signed in to Azure is not enough: the cache keeps its **own list of users**. Add yourself (by default a user gets full access to all commands and keys; Entra groups are not supported):

```bash
ME_ID=$(az ad signed-in-user show --query id --output tsv)
az redisenterprise database access-policy-assignment create \
  --resource-group $GROUP --cluster-name $CACHE --database-name default \
  --access-policy-assignment-name ai200user --access-policy-name default --object-id $ME_ID
```

(In the portal this is **Authentication > Microsoft Entra Authentication > User or service principal**.) Check the cache end to end with Azure CLI. It sends a `PING` with your Entra identity:

```bash
az redisenterprise test-connection --name $CACHE --resource-group $GROUP
```

Write the settings the scripts read into `.env`, then connect from Python. If you created the cache in the portal, type
these three lines at the end of `.env` yourself and save the file. The host name is on the cache's **Overview** page; leave out
the colon and the port:

```text
GROUP=rg-demo-ai200-redis
CACHE=<cache name>
REDIS_HOST=<host name without the port>
```

Then run `python 01-connect.py`. On the command line, these commands write the same three lines and run the script:

```bash
printf 'GROUP=%s\nCACHE=%s\n' "$GROUP" "$CACHE" >> .env
echo "REDIS_HOST=$(az redisenterprise show --name $CACHE --resource-group $GROUP --query hostName --output tsv)" >> .env
python 01-connect.py
```

The script prints `PING: True` and `GET: Hello from Azure Managed Redis!`. There is no password in the code: `redis-entraid` asks `DefaultAzureCredential` for a token for `https://redis.azure.com/.default`, uses your object ID as the user name and the token as the password, and renews the token before it expires. The connection is TLS only, on port 10000.

Check that the value stays in the cache after the script has ended: read it from another program. Type `python`, then one line
at a time:

```python
from connection import connect
r = connect()
r.get("Message")
exit
```

### Understanding and using Redis data types

```bash
python 02-data-types.py
```

One example of each type, with the commands that read it back: a **string** (and `INCR`, a counter), a **hash** (named fields under one key, like a row), a **list** (a queue: push on one end, pop from the other), a **set** (unique members, no order) and a **sorted set** (members ranked by a score: the most viewed help articles). The hash also gets `EXPIRE ... 600`, a time to live of 600 seconds, ten minutes, on the whole key, and the script prints the seconds left. Redis reads data by key. Searching by value needs a module such as RediSearch, which the vector lab uses. The script deletes its `demo:` keys when it ends.

The tags of the ticket are a key of their own (`demo:ticket:1001:tags`). The ticket's `EXPIRE` does not remove them.

Now change one field of a ticket. Type `python`, then one line at a time:

```python
from connection import connect
r = connect()
r.hset("ticket:1001", mapping={"title": "Cannot sign in", "status": "open"})
r.hset("ticket:1001", "status", "closed")
r.hgetall("ticket:1001")
r.delete("ticket:1001")
exit
```

The second `hset` answers `0`, because it counts only new fields. The status is now `closed`, and the title is still there.

### Expiration, eviction and invalidation: the notes behind the lab

Three different things keep a cache honest, and they answer different questions:

| Mechanism | Question it answers | Set with |
|---|---|---|
| **Expiration** (TTL) | How long may an entry live? | `EX` on `SET`, or `EXPIRE` on any key, in seconds |
| **Eviction** | Which entries go when memory is full? | the database's eviction policy |
| **Invalidation** | What happens when the source data changes? | your code: delete the key |

**Absolute and sliding expiration.** An *absolute* expiration is set once, when the entry is stored: it ends that many seconds later, however often the entry is read. This is the one for "purge AI summaries five minutes after creation, regardless of how often they are accessed" and "AI responses expire exactly 24 hours after they are cached": `SET key value EX 300`, or `EXPIRE key 86400`. *Sliding* expiration starts the time again on every read (a call to `EXPIRE` in the read path), so a popular entry never expires, and a stale one can stay a long time. `PERSIST` goes further: it removes the expiry, so the key lives until it is evicted or deleted, the opposite of a purge. A plain `SET` without `EX` on an existing key removes its TTL too, so give the time in the same command every time you store a copy. Sliding is something your code does on each read (an `EXPIRE`, or `GETEX key EX seconds` to read and renew in one command); the lab shows both.

**A TTL alone does not keep data fresh.** If the rule is "results stay for ten minutes, but must not be returned after the data changes", you need two things: a **ten-minute TTL on each key** (the cap on age) and **a delete of the affected keys when the source changes** (so a stale result cannot survive until the deadline). In the cache-aside pattern the application owns that: the code that writes the data deletes the cache entry. It changes the source first and deletes the key afterwards: the other way round, a read between the two steps can put the old value back into the cache. Making the TTL longer or shorter does not help, and neither does a change of eviction policy or more memory.

**Telling others.** When more than one reader holds the data (several API instances), the writer can also **publish an invalidation message on a Redis channel** (`PUBLISH`), and each reader subscribes (`SUBSCRIBE`) and removes the keys it holds. This is event-driven invalidation, and it is the reactive mechanism for catalog or metadata updates. Pub/Sub is fire and forget: a message goes to the subscribers connected at that moment, and a subscriber that was disconnected misses it. The TTL is what limits the damage, so keep both.

**Two things that sound related and are not.** *Persistence* (RDB snapshots, AOF) keeps data across a restart: durability, not freshness. *Keyspace notifications* report events such as a key expiring or being deleted, which is useful for monitoring. Neither one deletes a stale cache entry when your source data changes.

**Eviction.** When the cache is full, Redis removes keys by its eviction policy. The policies:

| Policy (CLI name) | Removes |
|---|---|
| `noeviction` (`NoEviction`) | nothing: writes that need memory fail |
| `allkeys-lru` (`AllKeysLRU`) | the least recently used keys, of any key |
| `allkeys-lfu` (`AllKeysLFU`) | the least frequently used keys, of any key |
| `volatile-lru`, `volatile-lfu` | the same, but only among keys that have a TTL |
| `volatile-ttl` (`VolatileTTL`) | keys with the shortest time left, among keys that have a TTL |
| `allkeys-random`, `volatile-random` | random keys |

The default is `VolatileLRU`. That is the policy to question when embeddings live under keys such as `doc:42` without a TTL: with a `volatile-*` policy, a key with no TTL can never be evicted, so memory fills with keys nobody reads. To keep the **frequently used embeddings in memory and let the rarely used ones go**, use an `allkeys-*` policy: `allkeys-lru` removes the least recently used, and `allkeys-lfu` follows access frequency most directly. `EXPIRE` is not an eviction strategy (it is a time limit on one key), `volatile-ttl` ignores how often a key is read, and `noeviction` means no key ever leaves. Eviction is a policy on the database. In the portal: the cache > **Settings > Advanced settings > Eviction policy**; look there before and after you change it (refresh the page). With the CLI you read and change it like this:

```bash
az redisenterprise database show --resource-group $GROUP --cluster-name $CACHE --query evictionPolicy --output tsv
az redisenterprise database update --resource-group $GROUP --cluster-name $CACHE --eviction-policy AllKeysLRU
az redisenterprise database update --resource-group $GROUP --cluster-name $CACHE --eviction-policy VolatileLRU
```

The first command prints `VolatileLRU` on a cache you have not changed; the second changes the policy; the third puts it back. The quickstart notes that a cache in a geo-replication group cannot change its eviction policy after it is created.

### Implement the cache-aside pattern with TTL and invalidation

```bash
python 03-cache-aside.py
```

The cache-aside pattern: look in Redis first; on a **miss**, call the slow source and store the result; on a **hit**, return it without touching the source. The slow source here is a simulated call (`time.sleep`), so nothing else has to exist. The output shows, in order:

- The first read is a miss and takes about as long as the simulated call; the second is a hit and takes a fraction of it.
- The key's **TTL**: the entry was stored with `EX=600`, ten minutes. The script prints the seconds left after the first read, waits two seconds, reads again and prints the seconds left again. The number went down: a plain read does not renew an absolute TTL.
- **Sliding expiration**, for contrast: a read that calls `EXPIRE` puts the TTL back to 600, and `PERSIST` turns it into `-1`, no expiry. Then the script sets the ten minutes again.
- **Invalidation.** The article changes in the backend, but nobody tells the cache, and the read still returns the old copy. Then `update_article()` does what a write path should do: change the source, `DEL` the cached key, and `PUBLISH` the key name on a channel. A thread that stands for a second API instance is subscribed to that channel and removes its own copy when the message arrives. The next read is a miss and caches the new article.

Expiry and eviction are different, as the notes above say: a TTL removes a key at a time you chose; eviction removes keys when memory is full, by the cache's eviction policy.

**Test what the delete does.** In `update_article()`, put `#` in front of the line with `r.delete(...)` and run the script again. In the last block, the second reader still drops its copy, but Redis returns the old title, because the key is still there. Then remove the `#`.

### Redis vector indexing and similarity search

```bash
python 04-vector-index.py
```

It stores six support documents as hashes whose key starts with `doc:`, each with its embedding and a ten-minute TTL, and then walks through three states for the first sample question. The code that stores a document is the code to be able to read:

```python
r.hset("doc:1", mapping={"title": "Password reset", "embedding": vector_bytes})
r.expire("doc:1", 600)
```

`HSET` writes the fields of a hash, and the embedding is one of them, as bytes. `EXPIRE` puts ten minutes (600 seconds) on the whole key. **Nothing in these two lines makes the vector searchable.** That takes an index:

1. **No index: the search finds nothing.** The script runs the nearest-neighbor query before any index exists, and prints what Redis answers: an error, not a list of results. The embeddings are in Redis, and that is not enough. If a chatbot's vector queries do not return matches while the embeddings are stored, the fix is to create a vector index on the field, with the right key prefix, vector type, dimension and distance metric, not to add a metadata index, geo-replication or a TTL.
2. **A FLAT index.** `FT.CREATE` with a `VECTOR` field. Redis indexes the hashes that already exist, in the background. The two queries then print their results:

```
*=>[KNN 3 @embedding $query_vec AS distance]
@category:{Billing}=>[KNN 3 @embedding $query_vec AS distance]
```

3. **An HNSW index.** The script drops the index (keeping the hashes) and creates it again on the same keys with `HNSW`, then runs the same two queries. Only one word in the `VectorField` changes.

What each part means:

- The schema needs a field of the **vector** type for the embedding (a numeric field holds a number, and a tag field holds a category to filter by), and an index configuration. `DIM` must equal your embedding model's output size, and `DISTANCE_METRIC` should be `COSINE` for text embeddings. The script reads the size from the model.
- `FLAT` is an exact search: it compares the query with every vector. Learn suggests it for small sets, under 10,000 vectors. `HNSW` is the approximate index for large sets: it builds a graph of neighbors, so a query follows the graph instead of reading every vector. It answers faster at scale, can miss a true neighbor, and uses more memory. For low-latency approximate search over a large retrieval workload, the choice is a vector field with an **HNSW** index. Its optional settings have defaults (`M` 16, `EF_CONSTRUCTION` 200, `EF_RUNTIME` 10); the lab leaves them out.
- A vector is stored as **raw bytes**, four per number (`FLOAT32`). Because Redis indexes a hash as soon as it is written, a document stored after the index exists is searchable without another step; and a hash that expires leaves the index with it.
- A KNN query needs `DIALECT 2`, and the query vector is bytes too. `KNN 3` returns the three nearest, however far away they are.
- `distance` is a distance, not a similarity: for `COSINE`, 0 means identical and 2 means opposite, and **smaller is closer**.
- The second query puts a tag filter before `=>`: Redis returns the three nearest among the documents that pass the filter. A tag index is metadata for filtering; it does not enable vector search by itself.

**An empty result without an error.** A missing index gives an error, but a wrong one can stay silent. In `create_index()`, change `prefix=["doc:"]` to `prefix=["docs:"]` and run the script again: you get two empty lists and no error, because no key starts with `docs:`. Change it back and run the script once more. The same happens with a vector whose length does not match `DIM`: `HSET` stores it, but the index leaves the hash out. `FT.INFO` shows it: `num_docs` counts the indexed documents, and `hash_indexing_failures` the ones that could not be added. The script prints both above each search.

**Where the embeddings come from.** With `EMBEDDING_DEPLOYMENT` and `AZURE_OPENAI_ENDPOINT` in `.env`, `models.py` calls your deployment, signed in with Microsoft Entra: an `OpenAI` client pointed at `<endpoint>/openai/v1/` with a bearer token for `https://ai.azure.com/.default`, and your deployment name as the model. Without them it reads `data/embeddings.json`, which is not in the repository. To write it, while you have a deployment of your own:

```bash
python make-fixture.py
```

### Build a semantic cache for AI responses

```bash
python 05-semantic-cache.py
```

A normal cache only helps when the key is identical. A semantic cache compares **meaning**. For each question the script follows five steps:

1. Embed the question with the same model that embedded the stored ones.
2. Search the stored questions for the nearest one (`KNN 1`).
3. If its distance is within `THRESHOLD`, **return the stored answer**: a hit, and the model is not called.
4. Otherwise it is a miss: ask the model (simulated here with a two-second sleep).
5. Store the question, its answer and the question's embedding, with a TTL.

The three sample questions in [data/questions.json](data/questions.json) show the cases: the first misses and is stored; the second asks the same thing in other words, so it should hit (with a threshold that fits your model); the third asks something different and should miss. Then the script waits for the TTL and asks the first question again: the stored answers have expired, so it misses. A miss prints the distance to the nearest stored question, and a hit prints the question it matched and the distance, so you can see why each one was a hit or a miss.

**Find the threshold with three runs.** The value in the file, 0.15, is Microsoft's example. With `text-embedding-3-small` your second question may well be further from the first than that, and then it misses. Change `THRESHOLD` and run the script again each time:

1. `THRESHOLD = 0`: everything misses, so you only measure. Note the distance of the second and of the third question.
2. A value a little above the distance of the second question, and well below that of the third: the second question is a hit, the third a miss.
3. `THRESHOLD = 1`: the invoice question gets the password answer, and no error tells you. (If it still misses, its distance is above 1.)

Then put the value you found back.

**The threshold is a judgement, not a constant.** `THRESHOLD` is a cosine distance: 0 to 2, lower is stricter. 0.15 is the value in Microsoft's tutorial; it is a starting point, not a recommendation for your data. If the reworded question misses, read its distance and raise the threshold a little; if different questions start to hit, lower it. Start strict, and loosen only when a test set of questions that should match and questions that must not match still gives correct answers. Two similar-sounding questions can need different answers.

Things a real cache also needs, and this one only hints at:

- **A TTL by use case.** Seconds to minutes for prices and status, hours to days for stable FAQ answers. The TTL is absolute, set when the answer is stored: a hit does not extend the entry's life, so a popular answer still expires on schedule.
- **Partitions.** The index and key prefix here carry a version (`support-v1`). A real cache also separates tenants, users and models, and changes the version when the prompt or the model changes; otherwise it can return an answer made under other rules.
- **An index for scale.** The lab uses `FLAT`, an exact search, because it holds three questions. A cache that keeps many thousands of answers would use `HNSW`, as `04-vector-index.py` shows.
- **Honest costs.** Every request still pays for an embedding and a Redis lookup. Only a hit saves the model call, so measure the hit rate before you count on savings.
- **Where not to cache.** Personalized, regulated, safety-critical or time-sensitive answers.

Microsoft's tutorial builds the same loop with the `redisvl` library (`SemanticCache`). This lab writes the steps by hand so each one is visible.

## Clean up

Delete everything this section created, the cache and the embedding model:

```bash
az group delete --name rg-demo-ai200-redis --yes --no-wait
```

**Coming back later?** `./setup.sh` makes the embedding model again, and `./start-at.sh cache` also makes the cache.

Cost: an Azure Managed Redis cache bills for every hour it exists, even when nothing uses it. The Azure OpenAI deployment bills per token used. Delete the group when you finish.
