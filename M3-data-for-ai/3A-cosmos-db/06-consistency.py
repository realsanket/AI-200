"""Consistency in code: the session token, and a client that asks for less.

Shows:  the x-ms-session-token header after a write; a second client (another node) reading with that token through
        session_token; CosmosClient(consistency_level=...), which can only weaken the account default; and the same
        override on one request. An override is for reads: a write follows the account default.
Needs:  the records from 02-create-read.py, `az login`, the data role, and a .env file. The account default is Session
        (the README creates it that way).
Run:    python 06-consistency.py
"""
import os

from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
endpoint, db, name = os.environ["COSMOS_ENDPOINT"], os.environ["COSMOS_DATABASE"], os.environ["COSMOS_CONTAINER"]


def open_container(**client_options):
    client = CosmosClient(endpoint, credential=DefaultAzureCredential(), **client_options)  # CosmosClient: the account
    return client.get_database_client(db).get_container_client(name)  # DatabaseProxy, then ContainerProxy


# Node A writes. After a write the server sends a session token, and the SDK keeps the headers of the last response.
node_a = open_container()
node_a.upsert_item({"id": "message-900", "conversationId": "chat-900", "role": "user", "message": "session demo",
                    "status": "new", "createdAt": "2026-03-04T12:00:00Z"})
token = node_a.client_connection.last_response_headers["x-ms-session-token"]
print("node A wrote; session token:", token)

# Another node is another client instance. It has no token of its own, so the token travels with the request:
# this is the "request options" of the exam (the .NET name; in Python it is the session_token argument of the call).
node_b = open_container()
item = node_b.read_item("message-900", partition_key="chat-900", session_token=token)
print("node B read node A's write:", item["id"])

# An override on the whole client: weaker than the account default only (the account default here is Session).
relaxed = open_container(consistency_level="Eventual")
print("relaxed client created with consistency_level='Eventual'; its reads may now be older, its writes still follow Session")
item = relaxed.read_item("message-900", partition_key="chat-900")
print("relaxed client read:", item["id"])

# An override on one request: the same idea for a single read. A request can only weaken the account default too.
# Consistent prefix is weaker than Session, so this read is allowed; Strong would not be.
row = node_b.read_item("message-900", partition_key="chat-900",
                       request_options={"consistencyLevel": "ConsistentPrefix"})
print("one read with ConsistentPrefix:", row["id"])

node_a.delete_item("message-900", partition_key="chat-900")
