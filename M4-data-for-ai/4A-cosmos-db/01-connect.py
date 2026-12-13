"""Connect to Azure Cosmos DB with Microsoft Entra: no key, no connection string.

Shows:  CosmosClient + DefaultAzureCredential, and two read-only calls that prove the sign-in works.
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
client = CosmosClient(endpoint, credential=DefaultAzureCredential())

print("Connected to", endpoint)

# Both calls only read metadata, which the data role allows (readMetadata). No item is touched.
print("Databases:", [db["id"] for db in client.list_databases()])

container = client.get_database_client(os.environ["COSMOS_DATABASE"]).get_container_client(
    os.environ["COSMOS_CONTAINER"]
)
properties = container.read()
print("Container:", properties["id"], "| partition key:", properties["partitionKey"]["paths"])
