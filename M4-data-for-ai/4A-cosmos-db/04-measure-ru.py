"""Measure what operations cost in request units (RUs), before and after a composite index.

Shows:  the x-ms-request-charge response header, a point read next to two queries that return the same items:
          A  WHERE status = ... ORDER BY createdAt              (works with the default index)
          B  WHERE status = ... ORDER BY status, createdAt      (a two-property ORDER BY: needs a composite index)
        Run it once, add the composite index from indexing-policy.json (README), then run it again.
Needs:  the records from 02-create-read.py, `az login`, the data role, and a .env file.
        With only a few records the charges barely differ: add more with `python 04-measure-ru.py --seed 500`.
Run:    python 04-measure-ru.py [--seed N]
"""
import argparse
import os
from datetime import UTC, datetime, timedelta

from azure.cosmos import CosmosClient, exceptions
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

parser = argparse.ArgumentParser()
parser.add_argument("--seed", type=int, default=0, help="add this many extra records first")
args = parser.parse_args()

load_dotenv()
client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())
container = client.get_database_client(os.environ["COSMOS_DATABASE"]).get_container_client(
    os.environ["COSMOS_CONTAINER"]
)


def request_charge():
    # The SDK keeps the headers of the last response it received.
    return float(container.client_connection.last_response_headers["x-ms-request-charge"])


start = datetime(2026, 3, 3, tzinfo=UTC)
for i in range(args.seed):
    container.upsert_item({
        "id": f"seed-{i:04d}", "conversationId": f"chat-seed-{i % 50:02d}", "role": "user",
        "message": f"Seed question {i}", "status": "new" if i % 2 else "answered",
        "createdAt": (start + timedelta(seconds=i)).isoformat(),
    })
if args.seed:
    print(f"added {args.seed} records")

container.read_item("message-001", partition_key="chat-101")
print(f"point read   : {request_charge():.2f} RU")

queries = {
    "query A": "SELECT * FROM c WHERE c.status = @status ORDER BY c.createdAt",
    "query B": "SELECT * FROM c WHERE c.status = @status ORDER BY c.status, c.createdAt",
}
for label, sql in queries.items():
    try:
        pages = container.query_items(
            sql, parameters=[{"name": "@status", "value": "new"}], enable_cross_partition_query=True
        ).by_page()
        count = 0
        total = 0.0
        for page in pages:  # a query can take several pages; each page has its own charge
            count += len(list(page))
            total += request_charge()
        print(f"{label}      : {count} items, {total:.2f} RU")
    except exceptions.CosmosHttpResponseError as error:
        print(f"{label}      : refused ({error.status_code}) {error.message.splitlines()[0]}")
