"""A simple semantic cache: reuse a stored answer when a new question means almost the same thing.

Shows: a question and its answer stored with the question's embedding, a vector search for the
nearest stored question, a distance threshold that decides hit or miss, and a TTL so answers expire.
The model call is simulated (time.sleep) and answers come from data/questions.json.
Needs: a cache created with the RediSearch module, REDIS_HOST in .env,
and an embedding deployment or data/embeddings.json.
Run:   python 05-semantic-cache.py
"""
import hashlib
import time

import redis
from redis.commands.search.field import VectorField
from redis.commands.search.index_definition import IndexDefinition, IndexType
from redis.commands.search.query import Query

from connection import connect
from models import embed, load_json, to_bytes

# One cache per model and prompt version, so an answer is never reused under another contract.
INDEX, PREFIX = "idx:semcache:support-v1", "semcache:support-v1:"
THRESHOLD = 0.15  # cosine distance, 0 to 2, lower is stricter: the value in Microsoft's example. With your model, the reworded question may still miss: tune it on your own questions.
TTL_SECONDS = 15  # short, so you can watch an answer expire; use longer for stable answers
QUESTIONS = load_json("questions.json")

r = connect()
try:
    r.ft(INDEX).dropindex(delete_documents=True)  # an empty cache for each run
except redis.ResponseError:
    pass
# FLAT is exact and fine for a handful of questions. A cache that holds many answers uses HNSW instead (see 04-vector-index.py).
r.ft(INDEX).create_index(
    [VectorField("embedding", "FLAT", {"TYPE": "FLOAT32", "DIM": len(embed(QUESTIONS[0]["question"])), "DISTANCE_METRIC": "COSINE"})],
    definition=IndexDefinition(prefix=[PREFIX], index_type=IndexType.HASH),
)


def ask_model(question):
    time.sleep(2)  # stands in for a slow, paid call to a chat model
    return next(item["answer"] for item in QUESTIONS if item["question"] == question)


def ask(question):
    start = time.perf_counter()
    vector = to_bytes(embed(question))
    query = Query("*=>[KNN 1 @embedding $vec AS distance]").return_fields("question", "answer", "distance").sort_by("distance").dialect(2)
    found = r.ft(INDEX).search(query, query_params={"vec": vector}).docs
    nearest = [doc for doc in found if hasattr(doc, "distance")]  # an entry that has just expired can still be listed, without its fields: a miss
    if nearest and float(nearest[0].distance) <= THRESHOLD:
        answer, outcome = nearest[0].answer, f"HIT  (matched '{nearest[0].question}', distance {float(nearest[0].distance):.3f})"
    else:
        answer = ask_model(question)
        key = PREFIX + hashlib.sha256(question.encode()).hexdigest()[:16]
        r.hset(key, mapping={"question": question, "answer": answer, "embedding": vector})
        r.expire(key, TTL_SECONDS)  # absolute: a later hit does not renew it. The entry disappears from Redis, and from the index, after the TTL
        distance = f"nearest stored question at distance {float(nearest[0].distance):.3f}" if nearest else "no stored question"
        outcome = f"MISS ({distance}; asked the model, stored the answer)"
    print(f"{question}\n  {outcome}\n  {time.perf_counter() - start:.2f} s: {answer}\n")


for item in QUESTIONS:
    ask(item["question"])

print(f"Waiting {TTL_SECONDS + 1} s for the stored answers to expire...\n")
time.sleep(TTL_SECONDS + 1)
ask(QUESTIONS[0]["question"])
r.ft(INDEX).dropindex(delete_documents=True)
r.close()
