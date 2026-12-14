"""The Redis data types an AI application uses: string, hash, list, set and sorted set.

Shows: one example of each, with the commands that read it back. Each type answers a different question.
Needs: the cache from the first lab, and REDIS_HOST in .env.
Run:   python 02-data-types.py
"""
from connection import connect

r = connect()

# String: one value per key. INCR counts atomically.
r.set("demo:greeting", "Hello, support")
r.incr("demo:tickets-opened")
r.incr("demo:tickets-opened")
print("string:", r.get("demo:greeting"), "| tickets opened:", r.get("demo:tickets-opened"))

# Hash: named fields under one key, like a row. Read one field or all of them.
r.hset("demo:ticket:1001", mapping={"title": "Cannot sign in", "status": "open", "category": "Security"})
print("hash:", r.hget("demo:ticket:1001", "status"), "|", r.hgetall("demo:ticket:1001"))

# EXPIRE sets a time to live, in seconds, on the whole key: all the fields of the hash go together, and 600 is ten minutes.
# Storing a hash does not make it searchable: that needs an index (04-vector-index.py).
r.expire("demo:ticket:1001", 600)
print("hash expires in", r.ttl("demo:ticket:1001"), "seconds (TTL is read in seconds; -1 would mean no expiry)")

# List: ordered, push at one end and pop at the other. A queue of tickets to handle.
r.rpush("demo:queue", "1001", "1002", "1003")
print("list: next up", r.lpop("demo:queue"), "| waiting", r.lrange("demo:queue", 0, -1))

# Set: unique members, no order. Tags without duplicates, and membership checks.
r.sadd("demo:ticket:1001:tags", "password", "sign-in", "password")
print("set:", sorted(r.smembers("demo:ticket:1001:tags")), "| has 'sign-in':", bool(r.sismember("demo:ticket:1001:tags", "sign-in")))

# Sorted set: members ranked by a score. The most viewed help articles.
r.zadd("demo:article-views", {"password-reset": 5, "download-invoice": 3, "cancel-subscription": 1})
r.zincrby("demo:article-views", 4, "download-invoice")
print("sorted set, most viewed first:", r.zrange("demo:article-views", 0, -1, desc=True, withscores=True))

r.delete("demo:greeting", "demo:tickets-opened", "demo:ticket:1001", "demo:queue", "demo:ticket:1001:tags", "demo:article-views")
print("Deleted the demo: keys")
r.close()
