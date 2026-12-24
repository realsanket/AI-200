"""Create a vector index in Redis, add items, and find the nearest ones.

Shows: vectors stored as bytes in hashes with a ten-minute TTL, a search that finds nothing because no index exists yet,
FT.CREATE with a vector field (FLAT, an exact search), then the same data under an HNSW index (an approximate search for
large sets). The score is a distance: smaller means closer.
Needs: a cache created with the RediSearch module, REDIS_HOST in .env,
and an embedding deployment or data/embeddings.json.
Run:   python 04-vector-index.py
"""
import time

import redis
from redis.commands.search.field import TagField, TextField, VectorField
from redis.commands.search.index_definition import IndexDefinition, IndexType
from redis.commands.search.query import Query

from connection import connect
from models import document_text, embed, load_json, to_bytes

INDEX = "idx:documents"
TTL_SECONDS = 600  # ten minutes
documents = load_json("documents.json")
dimensions = len(embed(document_text(documents[0])))
question = load_json("questions.json")[0]["question"]
query_vector = to_bytes(embed(question))

r = connect()
try:
    r.ft(INDEX).dropindex(delete_documents=True)  # start clean so the script can run again
except redis.ResponseError:
    pass  # there was no index yet


def create_index(algorithm):
    """The index watches every hash whose key starts with doc:. DIM must match the embedding model."""
    r.ft(INDEX).create_index(
        [
            TextField("title"),
            TagField("category"),
            VectorField("embedding", algorithm, {"TYPE": "FLOAT32", "DIM": dimensions, "DISTANCE_METRIC": "COSINE"}),
        ],
        definition=IndexDefinition(prefix=["doc:"], index_type=IndexType.HASH),
    )
    # Redis indexes the hashes that already exist in the background. A few hashes take no time; wait anyway.
    for _ in range(50):
        if str(r.ft(INDEX).info().get("indexing", "0")) == "0":
            break
        time.sleep(0.2)


def search(label):
    print(f"{label}:")
    info = r.ft(INDEX).info()  # an empty result raises no error, so show what the index really holds
    print(f"  in the index: {info['num_docs']} documents, {info['hash_indexing_failures']} indexing failures")
    for title, filter_ in (("Nearest 3", "*"), ("Nearest 3 in Billing", "@category:{Billing}")):
        query = Query(f"{filter_}=>[KNN 3 @embedding $query_vec AS distance]").return_fields("title", "category", "distance").sort_by("distance").dialect(2)
        print(f"  {title}:")
        for doc in r.ft(INDEX).search(query, query_params={"query_vec": query_vector}).docs:
            print(f"    distance {float(doc.distance):.3f}  {doc.title} ({doc.category})")


# 1. Store the documents. A hash holds the fields, and the embedding is a field of it, as raw bytes.
#    EXPIRE puts a ten-minute life on the whole key. Storing is not indexing: nothing here makes the vectors searchable.
for doc in documents:
    key = f"doc:{doc['id']}"
    r.hset(key, mapping={
        "title": doc["title"],
        "category": doc["category"],
        "embedding": to_bytes(embed(document_text(doc))),
    })
    r.expire(key, TTL_SECONDS)
print(f"Stored {len(documents)} hashes under doc:, each with a {TTL_SECONDS} s TTL ({dimensions} dimensions)")

print(f"\nQuestion: {question}")

# 2. Search before any index exists. The vectors are in Redis, but without a vector index there is nothing to search with.
print("\n1. Search with no index:")
try:
    r.ft(INDEX).search(Query("*=>[KNN 3 @embedding $query_vec AS distance]").dialect(2), query_params={"query_vec": query_vector})
except redis.ResponseError as error:
    print(f"  Redis says: {error}")

# 3. FLAT: an exact search that compares the query with every vector. Learn suggests it for sets under 10,000 vectors.
create_index("FLAT")
print()
search("2. With a FLAT index (exact)")

# 4. HNSW: a graph of neighbors, an approximate search for large sets. Drop the index but keep the hashes, then build the
#    other one on the same keys. Only the algorithm in the VectorField changes.
r.ft(INDEX).dropindex(delete_documents=False)
create_index("HNSW")
print()
search("3. With an HNSW index (approximate)")

r.ft(INDEX).dropindex(delete_documents=True)
r.close()
