"""Cache-aside: look in Redis first, fall back to the slow backend, remember the result.

Shows: a cache miss and a cache hit with their timings, a time to live (TTL) set with EX,
and invalidation with DEL when the data changes.
The "backend" is a simulated slow call (time.sleep), so nothing else needs to exist.
Needs: the cache from the first lab, and REDIS_HOST in .env.
Run:   python 03-cache-aside.py
"""
import json
import time

from connection import connect
from models import load_json

ARTICLES = {doc["id"]: doc for doc in load_json("documents.json")}
TTL_SECONDS = 30  # how long a cached article lives before Redis removes it

r = connect()


def slow_backend(article_id):
    time.sleep(1)  # stands in for a slow database or API call
    return ARTICLES[article_id]


def get_article(article_id):
    key = f"article:{article_id}"
    cached = r.get(key)
    if cached:
        return json.loads(cached), "hit"
    article = slow_backend(article_id)
    r.set(key, json.dumps(article), ex=TTL_SECONDS)
    return article, "miss"


def timed(article_id):
    start = time.perf_counter()
    article, result = get_article(article_id)
    print(f"  {result:<4} {time.perf_counter() - start:.3f} s  {article['title']}")


r.delete("article:1")
print("First read, then the same read again:")
timed(1)
timed(1)
print(f"TTL left on the key: {r.ttl('article:1')} s (set with EX={TTL_SECONDS})")

print("The article changes in the backend, but the cache still holds the old copy:")
ARTICLES[1] = {**ARTICLES[1], "title": "Password reset (updated)"}
timed(1)
r.delete("article:1")  # invalidation: remove the stale entry when the data changes
print("After DEL, the next read goes to the backend:")
timed(1)

r.delete("article:1")
r.close()
