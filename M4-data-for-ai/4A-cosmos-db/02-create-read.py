"""Create conversation records and read one back with a point read.

Shows:  create_item (the partition key value comes from the item itself), read_item (id + partition key value),
        and the two errors you meet first: 409 (the id already exists) and 404 (nothing there).
Needs:  the container from the README (partition key /conversationId), `az login`, the data role, and a .env file.
Run:    python 02-create-read.py
"""
import json
import os
from pathlib import Path

from azure.cosmos import CosmosClient, exceptions
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())
container = client.get_database_client(os.environ["COSMOS_DATABASE"]).get_container_client(
    os.environ["COSMOS_CONTAINER"]
)

items = json.loads((Path(__file__).parent / "data" / "conversations.json").read_text())

for item in items:
    try:
        container.create_item(item)
        print("created ", item["id"], "in", item["conversationId"])
    except exceptions.CosmosResourceExistsError:  # HTTP 409
        print("exists  ", item["id"], "(409: that id is already in that partition)")

# A point read needs the whole address: the id and the partition key VALUE (not the name of the property).
item = container.read_item("message-001", partition_key="chat-101")
print("read    ", item["id"], "->", item["message"])
print("properties added by Cosmos DB:", sorted(key for key in item if key.startswith("_")))

try:
    container.read_item("message-999", partition_key="chat-101")
except exceptions.CosmosResourceNotFoundError:  # HTTP 404
    print("not found: message-999 (404)")
