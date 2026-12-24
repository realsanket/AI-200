"""Create a Cosmos DB container that can hold and search vectors.

Shows:  the two policies a vector container needs, and that both are fixed when the container is created:
          vector-embedding-policy.json  what the numbers are (path, type, length, how closeness is measured)
          indexing-policy.json          the vector index, and the vector path left out of the normal index
Needs:  the database from setup.sh. Creating a container is a management operation, and Cosmos DB refuses it for a
        Microsoft Entra sign-in through this SDK (403), so this one script uses the account key. Read the key into the
        environment; it is never written to a file:
          export COSMOS_KEY="$(az cosmosdb keys list --name <account> --resource-group <group> --query primaryMasterKey --output tsv)"
Run:    python 02-create-vector-container.py [indexing-policy-file]
        The container is named by COSMOS_CONTAINER, and the indexing policy file defaults to indexing-policy.json. For a
        second container with the diskANN index (README): COSMOS_CONTAINER=articles-diskann python
        02-create-vector-container.py indexing-policy-diskann.json
"""
import json
import os
import sys
from pathlib import Path

from azure.cosmos import CosmosClient, PartitionKey
from dotenv import load_dotenv

load_dotenv()
here = Path(__file__).parent
vector_embedding_policy = json.loads((here / "vector-embedding-policy.json").read_text())
indexing_policy = json.loads((here / (sys.argv[1] if len(sys.argv) > 1 else "indexing-policy.json")).read_text())

client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=os.environ["COSMOS_KEY"])
database = client.get_database_client(os.environ["COSMOS_DATABASE"])

container = database.create_container_if_not_exists(
    id=os.environ["COSMOS_CONTAINER"],
    partition_key=PartitionKey(path="/id"),
    indexing_policy=indexing_policy,
    vector_embedding_policy=vector_embedding_policy,
    offer_throughput=400,  # dedicated to this container: vector search is not supported on shared throughput
)

properties = container.read()
print("Container     :", properties["id"])
print("Vector policy :", properties.get("vectorEmbeddingPolicy"))
print("Vector index  :", properties["indexingPolicy"].get("vectorIndexes"))
print("Both are set at creation: to try a different index type, make a second container.")
