"""Semantic search: embed the question, then ask Cosmos DB for the nearest articles.

Shows:  VectorDistance in SELECT (the score) and in ORDER BY (the ranking), TOP K to keep the best K, and the question
        embedded with the same model as the articles. The words of the question do not have to appear in the article.
Needs:  the stored articles from 03-store-embeddings.py, `az login`, the Cosmos DB data role, and a .env file. With
        AZURE_OPENAI_ENDPOINT set, the question is embedded by your deployment; empty, its vector comes from
        data/embeddings.json (made once by make-fixture.py), which holds only the default question.
Run:    python 04-search.py ["your question"]
"""
import json
import os
import sys
from pathlib import Path

from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
question = " ".join(sys.argv[1:]) or "Forgot my login password"
K = 3

if os.environ.get("AZURE_OPENAI_ENDPOINT"):
    token_provider = get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")
    openai = OpenAI(base_url=os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/", api_key=token_provider)
    response = openai.embeddings.create(model=os.environ["EMBEDDING_DEPLOYMENT"], input=question)
    embedding = response.data[0].embedding
else:
    fixture = json.loads((Path(__file__).parent / "data" / "embeddings.json").read_text())
    if question not in fixture["queries"]:
        sys.exit(f"data/embeddings.json only has: {list(fixture['queries'])}. Set AZURE_OPENAI_ENDPOINT to ask anything else.")
    embedding = fixture["queries"][question]

client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())
container = client.get_database_client(os.environ["COSMOS_DATABASE"]).get_container_client(
    os.environ["COSMOS_CONTAINER"]
)

# With the cosine distance function a higher score means closer, and ORDER BY puts the closest first.
results = container.query_items(
    query="SELECT TOP @k c.id, c.content, VectorDistance(c.embedding, @embedding) AS score "
    "FROM c ORDER BY VectorDistance(c.embedding, @embedding)",
    parameters=[{"name": "@k", "value": K}, {"name": "@embedding", "value": embedding}],
    enable_cross_partition_query=True,
)

print(f"Question: {question}\n")
for rank, item in enumerate(results, start=1):
    print(f"{rank}. {item['score']:.4f}  {item['id']}  {item['content']}")

print(f"\nRequest charge: {container.client_connection.last_response_headers['x-ms-request-charge']} RU")
