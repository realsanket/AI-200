"""Query, update and delete conversation records.

Shows:  a parameterized query inside one partition and across partitions, a range on the partition key (it needs every
        partition), messages per two-day window (DateTimeBin, counted in Python), replace_item guarded by the _etag, patch_item
        (change one property), and delete_item.
Needs:  the records from 02-create-read.py, `az login`, the data role, and a .env file.
Run:    python 03-query-update-delete.py
"""
import os
from collections import Counter

from azure.core import MatchConditions
from azure.cosmos import CosmosClient, exceptions
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())  # CosmosClient: the account
database = client.get_database_client(os.environ["COSMOS_DATABASE"])  # DatabaseProxy: found by name
container = database.get_container_client(os.environ["COSMOS_CONTAINER"])  # ContainerProxy: items and queries

# Query: values go in parameters, never into the query text. Naming the partition keeps it to one partition.
print("-- one conversation")
for item in container.query_items(
    query="SELECT c.id, c.role, c.message FROM c WHERE c.conversationId = @conversation",
    parameters=[{"name": "@conversation", "value": "chat-101"}],
    partition_key="chat-101",
):
    print(item["id"], item["role"], item["message"], sep=" | ")

print("-- every conversation, by status")
for item in container.query_items(
    query="SELECT c.id, c.conversationId FROM c WHERE c.status = @status",
    parameters=[{"name": "@status", "value": "new"}],
    enable_cross_partition_query=True,
):
    print(item["id"], item["conversationId"], sep=" | ")


def request_charge():
    # The SDK keeps the headers of the last response it received (the last page, if a query had several).
    return float(container.client_connection.last_response_headers["x-ms-request-charge"])


# A range on the partition key is not one partition: each value is its own logical partition.
print("-- > on the partition key, scoped to one partition: nothing, one partition cannot answer a range")
rows = list(container.query_items(
    query="SELECT c.id FROM c WHERE c.conversationId > @c", parameters=[{"name": "@c", "value": "chat-101"}],
    partition_key="chat-101"))
print(len(rows), "items,", f"{request_charge():.2f}", "RU")

print("-- > on the partition key, across partitions")
rows = list(container.query_items(
    query="SELECT c.id FROM c WHERE c.conversationId > @c", parameters=[{"name": "@c", "value": "chat-101"}],
    enable_cross_partition_query=True))
print(len(rows), "items,", f"{request_charge():.2f}", "RU")

# DateTimeBin gives the start of the window a date falls into. DateTimePart only extracts a part.
# The Python library does not support GROUP BY across partitions (Data Explorer does), so Python counts the windows.
print("-- messages per two-day window")
windows = Counter(container.query_items(
    query="SELECT VALUE DateTimeBin(c.createdAt, 'day', 2) FROM c",
    enable_cross_partition_query=True,
))
for window, messages in sorted(windows.items()):
    print(window, messages)

# Replace: send the whole item back. The _etag makes it fail if someone else changed the item since you read it.
item = container.read_item("message-001", partition_key="chat-101")
stale_etag = item["_etag"]
item["status"] = "answered"
item = container.replace_item(item["id"], item, etag=item["_etag"], match_condition=MatchConditions.IfNotModified)
print("replaced message-001 -> status", item["status"])

item["status"] = "closed"
try:
    container.replace_item(item["id"], item, etag=stale_etag, match_condition=MatchConditions.IfNotModified)
except exceptions.CosmosAccessConditionFailedError:  # HTTP 412
    print("refused: the item changed since that etag was read (412)")

# Patch: send only the change.
item = container.patch_item(
    "message-003", partition_key="chat-101", patch_operations=[{"op": "set", "path": "/status", "value": "answered"}]
)
print("patched message-003 -> status", item["status"])

# Delete: id and partition key value, like a point read.
try:
    container.delete_item("message-008", partition_key="chat-103")
    print("deleted message-008")
except exceptions.CosmosResourceNotFoundError:  # HTTP 404
    print("message-008 is already gone (404)")
