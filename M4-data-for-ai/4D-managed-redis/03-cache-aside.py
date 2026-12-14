"""Cache-aside: look in Redis first, fall back to the slow backend, remember the result.

Shows: a cache miss and a cache hit with their timings, an absolute time to live (TTL) set with EX that a read does not
renew, what sliding expiration and PERSIST would do instead, and invalidation when the data changes: delete the key, and
publish the change on a channel so another reader hears of it.
The "backend" is a simulated slow call (time.sleep), so nothing else needs to exist.
Needs: the cache from the first lab, and REDIS_HOST in .env.
Run:   python 03-cache-aside.py
"""
import json
import time

from connection import connect
from models import load_json

ARTICLES = {doc["id"]: doc for doc in load_json("documents.json")}
TTL_SECONDS = 600  # ten minutes: how long a cached article lives before Redis removes it
CHANNEL = "article-changes"  # where a change is announced

r = connect()


def slow_backend(article_id):
    time.sleep(1)  # stands in for a slow database or API call
    return ARTICLES[article_id]


def get_article(article_id, sliding=False):
    key = f"article:{article_id}"
    cached = r.get(key)
    if cached:
        if sliding:
            r.expire(key, TTL_SECONDS)  # sliding expiration: every read starts the ten minutes again
        return json.loads(cached), "hit"
    article = slow_backend(article_id)
    r.set(key, json.dumps(article), ex=TTL_SECONDS)  # absolute expiration: ten minutes from now, however often it is read
    return article, "miss"


def update_article(article_id, title):
    """The write path: change the source of truth, then make sure the cache cannot return the old copy."""
    ARTICLES[article_id] = {**ARTICLES[article_id], "title": title}
    r.delete(f"article:{article_id}")  # invalidation: remove the cached copy now, not when its TTL ends
    r.publish(CHANNEL, f"article:{article_id}")  # tell every other reader that this key changed


def timed(article_id, **options):
    start = time.perf_counter()
    article, result = get_article(article_id, **options)
    print(f"  {result:<4} {time.perf_counter() - start:.3f} s  {article['title']}")


r.delete("article:1")
print("First read, then the same read again:")
timed(1)
print(f"TTL left on the key after the first read: {r.ttl('article:1')} s (set with EX={TTL_SECONDS})")
time.sleep(2)
timed(1)
print(f"TTL left after waiting and reading again: {r.ttl('article:1')} s. It went down: a plain read does not renew an absolute TTL.")

print("\nSliding expiration, the other way: a read renews the TTL.")
timed(1, sliding=True)
print(f"TTL left: {r.ttl('article:1')} s. It is back to {TTL_SECONDS}, so a popular entry would never expire.")
r.persist("article:1")
print(f"After PERSIST the TTL is {r.ttl('article:1')}: -1 means no expiry at all, the opposite of purging after N minutes.")
r.expire("article:1", TTL_SECONDS)  # back to a ten-minute lifetime

# Another reader of the same data. In an application this is a second API instance that keeps its own copy in memory;
# here a thread plays that part, and removes its copy when a change is announced on the channel.
second_instance_copy = {"article:1": "the old copy"}


def on_change(message):
    second_instance_copy.pop(message["data"], None)
    print(f"  the second reader heard '{message['data']}' and dropped its copy")


listener = r.pubsub(ignore_subscribe_messages=True)
listener.subscribe(**{CHANNEL: on_change})
thread = listener.run_in_thread(sleep_time=0.1)
time.sleep(0.5)  # let the subscription reach the server before anything is published

print("\nThe article changes in the backend, and nobody tells the cache:")
ARTICLES[1] = {**ARTICLES[1], "title": "Password reset (changed behind the cache's back)"}
timed(1)
print("The read above still returned the old copy: it would, until the TTL ends.")
print("update_article() changes the source, deletes the cached key and publishes the change:")
update_article(1, "Password reset (updated)")
time.sleep(0.5)  # a published message goes to whoever is listening at that moment, so give the listener a moment
print("The next read goes to the backend and caches the new copy:")
timed(1)
print("The second reader's copy is gone:", "article:1" not in second_instance_copy)

thread.stop()
listener.close()
r.delete("article:1")
r.close()
