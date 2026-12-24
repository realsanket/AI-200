"""Read the change feed with the pull model: print every new or updated conversation record.

Shows:  query_items_change_feed(start_time="Beginning", mode="LatestVersion"), then continuation=<token> to ask only
        for what changed since the last read, and read_feed_ranges(), the slices of the container that different
        workers could read. You loop, wait and keep the token yourself: that is the pull model.
        This is NOT the change feed processor. The Python SDK has no change feed processor; push-style processing
        with leases is the Azure Functions Cosmos DB trigger (the Azure Functions section builds it).
Needs:  the records from 02-create-read.py, `az login`, the data role (it includes readChangeFeed), and a .env file.
Run:    python 05-change-feed.py   (Ctrl+C stops it). In another window, add or edit an item in Data Explorer,
        or run 03-query-update-delete.py, and watch the changes arrive.
"""
import os
import time

from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())  # CosmosClient: the account
database = client.get_database_client(os.environ["COSMOS_DATABASE"])  # DatabaseProxy: found by name
container = database.get_container_client(os.environ["COSMOS_CONTAINER"])  # ContainerProxy: items and queries

# The container is read in slices called feed ranges, one per physical partition. With the pull model each slice could
# go to a different worker, and each worker would keep the continuation token of its own slice.
ranges = list(container.read_feed_ranges())
print(f"{len(ranges)} feed range(s), one per physical partition; each one could be read by a different worker")

token = None  # the bookmark; keep it in a file or a database if the reader must survive a restart
print("Reading the change feed from the beginning. Ctrl+C to stop.")
try:
    while True:
        if token:
            changes = container.query_items_change_feed(continuation=token)
        else:
            # LatestVersion is the default mode: inserts and updates, the latest state of each item, no deletes.
            # mode="AllVersionsAndDeletes" also returns deletes; it needs continuous backup on the account and can
            # start only from now or from a continuation token (see the README).
            changes = container.query_items_change_feed(start_time="Beginning", mode="LatestVersion")

        for item in changes:  # the loop ends when there is nothing newer to read
            print(item.get("conversationId"), item.get("id"), item.get("status"), item.get("message"), sep=" | ")

        token = container.client_connection.last_response_headers["etag"]
        time.sleep(5)
except KeyboardInterrupt:
    print("\nStopped. Restarting without the token would read from the beginning again.")
