# M4 · Develop AI solutions using Azure data services

How an AI application stores, retrieves and searches information: conversations in Cosmos DB, embeddings and vector search, retrieval in PostgreSQL, and a semantic cache in Redis. Each section has its own small dataset and its own resources.

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [4A · Azure Cosmos DB for NoSQL](4A-cosmos-db/) | AI support conversation storage | `rg-demo-ai200-m4-cosmos` |
| [4B · Embeddings and vector search with Cosmos DB](4B-vector-search/) | semantic search over support articles | `rg-demo-ai200-m4-vectors` |
| [4C · Azure Database for PostgreSQL](4C-postgresql/) | knowledge retrieval for a RAG application | `rg-demo-ai200-m4-postgres` |
| [4D · Azure Managed Redis](4D-managed-redis/) | faster AI answers with a semantic cache | `rg-demo-ai200-m4-redis` |

## Choosing the right data service

The last lecture of the module compares the three services. It has no files and creates nothing in Azure.

| Requirement | Service to consider |
|---|---|
| Flexible conversation records at scale | Cosmos DB |
| Relational data and metadata-filtered retrieval | PostgreSQL |
| Low-latency caching and short-lived data | Redis |
| Semantic retrieval | compare all three against the workload's requirements |
