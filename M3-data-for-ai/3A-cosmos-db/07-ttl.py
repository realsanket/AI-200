"""Time to live: an item with no ttl follows the container, ttl 5 goes sooner, ttl -1 stays.

Shows:  a container whose default TTL is 20 seconds, and three items: one with no ttl (it follows the container), one
        with "ttl": 5 (it goes sooner) and one with "ttl": -1 (it stays). 0 would not mean "never".
Needs:  the throwaway container ttl-demo from the README (default TTL 20 s), `az login`, the data role, and a .env file.
Run:    python 07-ttl.py
"""
import os
import time

from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())  # CosmosClient: the account
database = client.get_database_client(os.environ["COSMOS_DATABASE"])  # DatabaseProxy: found by name
container = database.get_container_client("ttl-demo")  # ContainerProxy: the throwaway container

base = {"conversationId": "chat-ttl", "role": "user", "status": "new", "createdAt": "2026-03-04T12:00:00Z"}
container.upsert_item({**base, "id": "follows-container", "message": "no ttl of its own"})
container.upsert_item({**base, "id": "short", "message": "ttl 5", "ttl": 5})
container.upsert_item({**base, "id": "never", "message": "ttl -1", "ttl": -1})


def show(label):
    # An expired item stops appearing in query results at once, even before the background delete removes it.
    alive = {row["id"] for row in container.query_items("SELECT c.id FROM c", partition_key="chat-ttl")}
    print(label)
    for item_id in ("follows-container", "short", "never"):
        print(" ", item_id, ":", "still there" if item_id in alive else "expired")


time.sleep(10)
show("after about 10 seconds (ttl 5 is over, the container's 20 is not):")
time.sleep(20)
show("after about 30 seconds (the container's 20 seconds are over too):")
