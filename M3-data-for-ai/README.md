# M3 · Develop AI solutions using Azure data services

How an AI application stores, retrieves and searches information: conversations in Cosmos DB, embeddings and vector search, retrieval in PostgreSQL, and a semantic cache in Redis. Each section has its own small dataset and its own resources.

Before this module: [M2, secrets and configuration](../M2-security-and-configuration/). After it: [M4, events and serverless](../M4-event-driven-applications/), where an Azure Function picks up the Cosmos DB change feed.

![Choosing the right data service: four example workloads, each with its Azure service and the setting that decides it](images/what-you-build.png)

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [3A · Azure Cosmos DB for NoSQL](3A-cosmos-db/) | AI support conversation storage | `rg-demo-ai200-cosmos` |
| [3B · Embeddings and vector search with Cosmos DB](3B-vector-search/) | semantic search over support articles | `rg-demo-ai200-vectors` |
| [3C · Azure Database for PostgreSQL](3C-postgresql/) | knowledge retrieval for a RAG application | `rg-demo-ai200-postgres` |
| [3D · Azure Managed Redis](3D-managed-redis/) | faster AI answers with a semantic cache | `rg-demo-ai200-redis` |

## Choosing the right data service

The last lecture of the module, "Choosing between Cosmos DB, PostgreSQL and Azure Managed Redis" (3E), compares the three services. It has no files and creates nothing in Azure. Start from the requirement, then find the setting that answers it:

| Requirement | Service to consider | The setting that decides |
|---|---|---|
| Flexible conversation records at scale, billed in RU | Cosmos DB | partition key, indexing policy (selective, composite), autoscale |
| Documents, metadata and vectors in one place | Cosmos DB | vector index type: flat, quantizedFlat, diskANN |
| Reactions to every new or updated record | Cosmos DB | change feed, lease container, Functions trigger |
| Reads that must be the latest, or only a bounded age | Cosmos DB | consistency level: Strong, bounded staleness |
| Relational data and metadata-filtered retrieval | PostgreSQL | `WHERE` plus `ORDER BY embedding <=> q`, B-tree, HNSW built after the load |
| Vector search that must stay in memory | PostgreSQL | memory per vCore, `shared_buffers`, storage auto-grow |
| Many short connections | PostgreSQL | PgBouncer in transaction mode, a pool with a maximum size |
| Low-latency caching and short-lived data | Redis | absolute TTL on each key, delete or publish on change, `allkeys-lru` |
| Semantic retrieval or a semantic cache | compare all three against the workload | HNSW for large approximate search; threshold for a cache hit |

A support assistant uses all three at once: the chats live in Cosmos DB (3A, partitioned by conversation, with the change feed telling other parts of the system when something is new), the help articles with their metadata live in PostgreSQL or in Cosmos DB with vectors (3B, 3C), and the answers to questions that keep coming back sit in Redis (3D). A small shop can start with the one service that already holds its data, and add another one when a measurement gives a reason. The vector choice follows the workload's other needs, not the vector search alone: if the articles are relational and filtered by category, PostgreSQL; if the documents are flexible and already in Cosmos DB, keep their vectors beside them.

### The same question in three dialects

"The five most similar articles, only from one category" is the same idea in each service. What changes is the language, and the index each one needs:

```sql
-- Cosmos DB for NoSQL (3B): a vector index on /embedding
SELECT TOP 5 c.id, VectorDistance(c.embedding, @embedding) AS score
FROM c
WHERE c.category = 'Finance'
ORDER BY VectorDistance(c.embedding, @embedding)

-- PostgreSQL with pgvector (3C): an HNSW index, built after the load, and a B-tree on the filter column
SELECT id, title FROM documents
WHERE category = 'Finance'
ORDER BY embedding <=> $1::vector
LIMIT 5

-- Redis (3D): a vector field with an HNSW index, and a tag field for the filter (DIALECT 2)
@category:{Finance}=>[KNN 5 @embedding $vec AS distance]
```

In each one the filter is an equality on the metadata, the ranking is by how close the vectors are, and one word cuts the list to five: `TOP 5`, `LIMIT 5`, `KNN 5`. The score turns round, so you cannot copy a limit from one service to another: with cosine, Cosmos DB returns a similarity (high is close), while PostgreSQL and Redis return a distance (low is close). The data in this module has no `category` on the Cosmos DB articles; the shape of the query is what matters.

### One index, three trade-offs

| | Cosmos DB | PostgreSQL | Redis |
|---|---|---|---|
| Exact search | `flat`, up to 505 dimensions | no vector index (a sequential scan) | `FLAT` |
| Approximate search | `quantizedFlat`, `diskANN` | `HNSW`, `IVFFlat` | `HNSW` |
| What to remember | `quantizedFlat` and `diskANN` need at least 1,000 vectors; no vector search on shared throughput | build the index after the bulk load; it must fit in memory to stay fast; `HNSW` and `IVFFlat` index a `vector` column of up to 2,000 dimensions | the index is a separate step: stored vectors are not searchable until it exists; RediSearch is chosen when the cache is created, and the Flash Optimized tier does not have it |

### Freshness

Each service has its own answer to "how current is what I read?". In **Cosmos DB** you choose the weakest consistency level that meets the need: Strong when every read must see the latest write, bounded staleness when a bounded age is acceptable, session or weaker when it is not worth the cost (Strong and bounded staleness reads cost about twice the RUs). In **Redis** a cached copy is only as fresh as its TTL, so the pattern is an absolute TTL on every key plus a delete (or a published invalidation) when the source changes.

### Identity

No lab in this module uses a key. **Cosmos DB** takes Microsoft Entra sign-in with a data role (`Cosmos DB Built-in Data Contributor`), and the `Cosmos DB Operator` role manages the account without being able to read its keys. **PostgreSQL** accepts Microsoft Entra sign-in with the token as the password, and an application uses a managed identity for it, with a connection pool that has a maximum size. **Redis** takes a token from Microsoft Entra through the `redis-entraid` provider, and keeps its own list of users.

### The lever of each service

| Service | The cost or performance lever |
|---|---|
| Cosmos DB | RUs: the indexing policy, the partition key, autoscale, the consistency level |
| PostgreSQL | compute: vCores for CPU, memory per vCore and `shared_buffers` for the vector index, storage and its auto-grow, a pool for connections |
| Redis | memory: the eviction policy (`allkeys-lru`), the TTL of each key |

Read the requirement's own words (RU minimized, index stays in RAM, expires after ten minutes) and pick the lever that matches. None of the three services is better; each one is for something.
