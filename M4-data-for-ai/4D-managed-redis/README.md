# 4D · Azure Managed Redis

How Redis makes an AI application faster. The example is **faster AI answers with a semantic cache**: Redis as a cache in front of a slow call, as a vector database that finds items by meaning, and finally as a cache that reuses an answer when a new question means almost the same as one it has already answered.

This is **Azure Managed Redis**, not Azure Cache for Redis: it listens on port 10000 (Azure Cache for Redis uses 6380) and is managed with `az redisenterprise`.

## Starting state

Before the first lab you need:

- Python 3.13 and the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli), signed in with `az login`.
- Optionally, an **embedding model**: an Azure OpenAI resource with an embedding deployment. `setup.sh` makes it, because embeddings are taught in their own section and this section only calls them. It also gives your user the `Cognitive Services OpenAI User` role and writes `.env`:

  ```bash
  ./setup.sh
  ```

- Without a model, the scripts read [data/embeddings.json](data/embeddings.json), the embeddings of the documents and questions, instead of calling a deployment. `make-fixture.py` writes that file from your own deployment.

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
| Azure Managed Redis and caching | no files: a concept |
| Create Azure Managed Redis and connect from Python | README section below, `01-connect.py`, `connection.py` |
| Redis data types | `02-data-types.py` |
| Expiration, eviction and invalidation | no files: a concept (the `03-cache-aside.py` lab uses it) |
| Implement cache-aside with expiry and invalidation | `03-cache-aside.py`, `data/documents.json` |
| Redis vector indexing and similarity search | `04-vector-index.py`, `models.py`, `make-fixture.py` |
| Build a simple semantic cache | `05-semantic-cache.py`, `data/questions.json` |

### Create Azure Managed Redis and connect from Python

Two choices are made when the cache is created and **cannot be changed afterwards**, so make them now for everything in this section:

- **Modules.** Vector search is a Redis module, RediSearch. You can only add modules when you create the cache.
- **Clustering policy.** Every Azure Managed Redis cache is split into shards inside. The Enterprise policy puts one endpoint in front of them, so a plain `redis.Redis` client works. The CLI's default is the OSS policy, where the client must speak the Redis Cluster API (`redis.cluster.RedisCluster`), and **RediSearch is not supported with the OSS policy**.

Name things. The cache name becomes part of its address, so it must be unique in the region:

```bash
GROUP=rg-demo-ai200-m4-redis
LOCATION=eastus2
CACHE=redis-ai200-$RANDOM$RANDOM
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

Write the settings the scripts read into `.env`, then connect from Python:

```bash
echo "REDIS_HOST=$(az redisenterprise show --name $CACHE --resource-group $GROUP --query hostName --output tsv)" >> .env
python 01-connect.py
```

The script prints `PING: True` and `GET: Hello from Azure Managed Redis!`. There is no password in the code: `redis-entraid` asks `DefaultAzureCredential` for a token for `https://redis.azure.com/.default`, uses your object ID as the user name and the token as the password, and renews the token before it expires. The connection is TLS only, on port 10000.

### Redis data types

```bash
python 02-data-types.py
```

One example of each type, with the commands that read it back: a **string** (and `INCR`, a counter), a **hash** (named fields under one key, like a row), a **list** (a queue: push on one end, pop from the other), a **set** (unique members, no order) and a **sorted set** (members ranked by a score: the most viewed help articles). Redis reads data by key. Searching by value needs a module such as RediSearch, which the vector lab uses. The script deletes its `demo:` keys when it ends.

### Implement cache-aside with expiry and invalidation

```bash
python 03-cache-aside.py
```

The cache-aside pattern: look in Redis first; on a **miss**, call the slow source and store the result; on a **hit**, return it without touching the source. The slow source here is a simulated call (`time.sleep`), so nothing else has to exist. The output shows:

- The first read is a miss and takes about as long as the simulated call; the second is a hit and takes a fraction of it.
- The key's **TTL**: the entry was stored with `EX`, so Redis removes it by itself when the time is up.
- **Invalidation.** The article changes in the backend, but until the entry expires the cache still returns the old copy. Deleting the key with `DEL` makes the next read fetch the new one.

Expiry and eviction are different. A TTL removes a key at a time you chose; eviction removes keys when memory is full, by the cache's eviction policy. The default is `volatile-lru`: only keys that have a TTL are candidates for eviction, so a cache entry stored without a TTL is never evicted.

### Redis vector indexing and similarity search

```bash
python 04-vector-index.py
```

It creates an index on the hashes whose key starts with `doc:`, stores six support documents each with its embedding, and runs two queries for the first sample question:

```
*=>[KNN 3 @embedding $query_vec AS distance]
@category:{Billing}=>[KNN 3 @embedding $query_vec AS distance]
```

What each part means:

- `FT.CREATE` with a `VECTOR` field. `DIM` must equal your embedding model's output size, and `DISTANCE_METRIC` should be `COSINE` for text embeddings. The script reads the size from the model.
- The algorithm is `FLAT`, an exact search; Learn suggests it for small sets, under 10,000 vectors. `HNSW` is the approximate index for large sets: change the word in `VectorField` and the index builds a graph instead.
- A vector is stored as **raw bytes**, four per number (`FLOAT32`). Redis indexes a hash in the background as soon as you write it; there is no separate indexing step.
- A KNN query needs `DIALECT 2`, and the query vector is bytes too. `KNN 3` returns the three nearest, however far away they are.
- `distance` is a distance, not a similarity: for `COSINE`, 0 means identical and 2 means opposite, and **smaller is closer**.
- The second query puts a tag filter before `=>`: Redis narrows to Billing documents first and finds the nearest three among them.

**Where the embeddings come from.** With `EMBEDDING_DEPLOYMENT` and `AZURE_OPENAI_ENDPOINT` in `.env`, `models.py` calls your deployment, signed in with Microsoft Entra: an `OpenAI` client pointed at `<endpoint>/openai/v1/` with a bearer token for `https://ai.azure.com/.default`, and your deployment name as the model. Without them it reads `data/embeddings.json`. To write that file from your own deployment:

```bash
python make-fixture.py
```

### Build a simple semantic cache

```bash
python 05-semantic-cache.py
```

A normal cache only helps when the key is identical. A semantic cache compares **meaning**. For each question the script follows five steps:

1. Embed the question with the same model that embedded the stored ones.
2. Search the stored questions for the nearest one (`KNN 1`).
3. If its distance is within `THRESHOLD`, **return the stored answer**: a hit, and the model is not called.
4. Otherwise it is a miss: ask the model (simulated here with a two-second sleep).
5. Store the question, its answer and the question's embedding, with a TTL.

The three sample questions in [data/questions.json](data/questions.json) show the cases: the first misses and is stored; the second asks the same thing in other words and should hit; the third asks something different and should miss. Then the script waits for the TTL and asks the first question again: the stored answers have expired, so it misses. The output prints the nearest stored question and its distance for every lookup, so you can see why each one was a hit or a miss.

**The threshold is a judgement, not a constant.** `THRESHOLD` is a cosine distance: 0 to 2, lower is stricter. 0.15 is the value in Microsoft's tutorial; it is a starting point, not a recommendation for your data. If the reworded question misses, read its distance and raise the threshold a little; if different questions start to hit, lower it. Start strict, and loosen only when a test set of questions that should match and questions that must not match still gives correct answers. Two similar-sounding questions can need different answers.

Things a real cache also needs, and this one only hints at:

- **A TTL by use case.** Seconds to minutes for prices and status, hours to days for stable FAQ answers. Here a hit does not extend the entry's life, so a popular answer still expires.
- **Partitions.** The index and key prefix here carry a version (`support-v1`). A real cache also separates tenants, users and models, and changes the version when the prompt or the model changes; otherwise it can return an answer made under other rules.
- **Honest costs.** Every request still pays for an embedding and a Redis lookup. Only a hit saves the model call, so measure the hit rate before you count on savings.
- **Where not to cache.** Personalized, regulated, safety-critical or time-sensitive answers.

Microsoft's tutorial builds the same loop with the `redisvl` library (`SemanticCache`). This lab writes the steps by hand so each one is visible.

## Clean up

Delete everything this section created, the cache and the embedding model:

```bash
az group delete --name rg-demo-ai200-m4-redis --yes --no-wait
```

Cost: an Azure Managed Redis cache bills for every hour it exists, even when nothing uses it. The Azure OpenAI deployment bills per token used. Delete the group when you finish.
