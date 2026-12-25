"""Measure what operations cost in request units (RUs), before and after changing the indexing policy.

Shows:  the x-ms-request-charge response header: a point read, the write of a record with 30 properties, and queries.
          A  WHERE status = ... ORDER BY createdAt              (works with the default index)
          B  WHERE status = ... ORDER BY status, createdAt      (a two-property ORDER BY: needs a composite index)
          C  WHERE status = ... ORDER BY status, createdAt DESC (mixed directions: needs its own composite index)
          D  WHERE message = ...                                (served by an index on /message, if there is one)
        Run it once, apply a policy from the README, then run it again and compare.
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
client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())  # CosmosClient: the account
database = client.get_database_client(os.environ["COSMOS_DATABASE"])  # DatabaseProxy: found by name
container = database.get_container_client(os.environ["COSMOS_CONTAINER"])  # ContainerProxy: items and queries


def request_charge():
    # The SDK keeps the headers of the last response it received.
    return float(container.client_connection.last_response_headers["x-ms-request-charge"])


def write_charge():
    # A record with 30 properties: every indexed property adds to the cost of the write.
    probe = {"id": "probe-1", "conversationId": "chat-probe", "role": "user", "message": "probe", "status": "new",
             "createdAt": "2026-03-05T00:00:00Z", **{f"attr{n:02d}": f"value {n}" for n in range(24)}}
    try:
        container.delete_item("probe-1", partition_key="chat-probe")
    except exceptions.CosmosResourceNotFoundError:
        pass
    container.create_item(probe)
    return request_charge()


start = datetime(2026, 3, 3, tzinfo=UTC)
for i in range(args.seed):
    container.upsert_item({
        "id": f"seed-{i:04d}", "conversationId": f"chat-seed-{i % 50:02d}", "role": "user",
        "message": f"Seed question {i}", "status": "new" if i % 2 else "answered",
        # spread over several days; the same ISO 8601 shape as the sample file
        "createdAt": (start + timedelta(minutes=30 * i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
if args.seed:
    print(f"added {args.seed} records")

container.read_item("message-001", partition_key="chat-101")
print(f"point read   : {request_charge():.2f} RU")
print(f"write (30 props): {write_charge():.2f} RU")

queries = {
    "query A": ("SELECT * FROM c WHERE c.status = @value ORDER BY c.createdAt", "new"),
    "query B": ("SELECT * FROM c WHERE c.status = @value ORDER BY c.status, c.createdAt", "new"),
    "query C": ("SELECT * FROM c WHERE c.status = @value ORDER BY c.status, c.createdAt DESC", "new"),
    "query D": ("SELECT * FROM c WHERE c.message = @value", "Seed question 7"),
}
for label, (sql, value) in queries.items():
    try:
        charges = []  # one charge for each page the service sends
        items = list(container.query_items(
            sql, parameters=[{"name": "@value", "value": value}], enable_cross_partition_query=True,
            enable_scan_in_query=(label == "query D"),  # D may read every item when a policy leaves /message out
            response_hook=lambda headers, _: charges.append(float(headers["x-ms-request-charge"])),
        ))
        print(f"{label}      : {len(items)} items, {sum(charges):.2f} RU")
    except exceptions.CosmosHttpResponseError as error:
        print(f"{label}      : refused ({error.status_code}) {error.message.splitlines()[0]}")
