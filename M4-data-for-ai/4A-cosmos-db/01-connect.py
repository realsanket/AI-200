"""Connect to Azure Cosmos DB with Microsoft Entra: no key, no connection string.

Shows:  CosmosClient + DefaultAzureCredential, the order of the SDK objects (client, then database, then container),
        and two read-only calls that prove the sign-in works.
Needs:  `az login`, the Cosmos DB Built-in Data Contributor role on the account (see the README), and a .env file
        (copy .env.example).
Run:    python 01-connect.py
"""
import os

from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
endpoint = os.environ["COSMOS_ENDPOINT"]

# The client is the front door: an address (the endpoint) and a credential. Locally the credential uses your
# `az login`; in Azure it uses the app's managed identity. No code changes between the two.
client = CosmosClient(endpoint, credential=DefaultAzureCredential())  # CosmosClient: the account

print("Connected to", endpoint)

# Both calls only read metadata, which the data role allows (readMetadata). No item is touched.
print("Databases:", [db["id"] for db in client.list_databases()])

# The order is always: client (the account), database (by name), container (by name), then the item calls and queries.
# The .NET SDK calls the last two objects Database and Container; in Python they are DatabaseProxy and ContainerProxy.
database = client.get_database_client(os.environ["COSMOS_DATABASE"])  # DatabaseProxy: found by name
container = database.get_container_client(os.environ["COSMOS_CONTAINER"])  # ContainerProxy: items and queries
properties = container.read()
print("Container:", properties["id"], "| partition key:", properties["partitionKey"]["paths"])
