"""Create a vector index in Redis, add items, and find the nearest ones.

Shows: FT.CREATE with a vector field, vectors stored as bytes in hashes, and a KNN query
(plain, then filtered by category). The score is a distance: smaller means closer.
Needs: a cache created with the RediSearch module, REDIS_HOST in .env,
and an embedding deployment or data/embeddings.json.
Run:   python 04-vector-index.py
"""
import redis
from redis.commands.search.field import TagField, TextField, VectorField
from redis.commands.search.index_definition import IndexDefinition, IndexType
from redis.commands.search.query import Query

from connection import connect
from models import document_text, embed, load_json, to_bytes

INDEX = "idx:documents"
documents = load_json("documents.json")
dimensions = len(embed(document_text(documents[0])))

r = connect()
try:
    r.ft(INDEX).dropindex(delete_documents=True)  # start clean so the script can run again
except redis.ResponseError:
    pass  # there was no index yet

# The index watches every hash whose key starts with doc:. DIM must match the embedding model.
r.ft(INDEX).create_index(
    [
        TextField("title"),
        TagField("category"),
        VectorField("embedding", "FLAT", {"TYPE": "FLOAT32", "DIM": dimensions, "DISTANCE_METRIC": "COSINE"}),
    ],
    definition=IndexDefinition(prefix=["doc:"], index_type=IndexType.HASH),
)
for doc in documents:
    r.hset(f"doc:{doc['id']}", mapping={
        "title": doc["title"],
        "category": doc["category"],
        "embedding": to_bytes(embed(document_text(doc))),
    })
print(f"Indexed {len(documents)} documents ({dimensions} dimensions, FLAT = exact search)")

question = load_json("questions.json")[0]["question"]
query_vector = to_bytes(embed(question))
print(f"\nQuestion: {question}")
for label, filter_ in (("Nearest 3", "*"), ("Nearest 3 in Billing", "@category:{Billing}")):
    query = Query(f"{filter_}=>[KNN 3 @embedding $query_vec AS distance]").return_fields("title", "category", "distance").sort_by("distance").dialect(2)
    print(f"{label}:")
    for doc in r.ft(INDEX).search(query, query_params={"query_vec": query_vector}).docs:
        print(f"  distance {float(doc.distance):.3f}  {doc.title} ({doc.category})")
r.close()
