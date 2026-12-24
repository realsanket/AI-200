"""Embed each support article and store it in Cosmos DB next to its text.

Shows:  one embeddings request for all the articles, then upsert_item with the vector in the `embedding` property
        (the path the container's vector policy names).
Needs:  the vector container from 02-create-vector-container.py, `az login`, the Cosmos DB data role (setup.sh gave it
        to you), and a .env file. With AZURE_OPENAI_ENDPOINT set, the vectors come from your deployment; empty, they
        come from data/embeddings.json (made once by make-fixture.py).
Run:    python 03-store-embeddings.py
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
data = Path(__file__).parent / "data"
articles = json.loads((data / "articles.json").read_text())

if os.environ.get("AZURE_OPENAI_ENDPOINT"):
    token_provider = get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")
    openai = OpenAI(base_url=os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/", api_key=token_provider)
    response = openai.embeddings.create(
        model=os.environ["EMBEDDING_DEPLOYMENT"], input=[article["content"] for article in articles]
    )
    vectors = [item.embedding for item in sorted(response.data, key=lambda item: item.index)]
else:
    print("AZURE_OPENAI_ENDPOINT is empty: using the saved embeddings in data/embeddings.json")
    fixture = json.loads((data / "embeddings.json").read_text())  # run make-fixture.py once to create it
    vectors = [fixture["articles"][article["id"]] for article in articles]

client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())
container = client.get_database_client(os.environ["COSMOS_DATABASE"]).get_container_client(
    os.environ["COSMOS_CONTAINER"]
)

# Check before anything is saved: one vector for each article, and each as long as the container's vector policy says.
policy = container.read()["vectorEmbeddingPolicy"]["vectorEmbeddings"][0]
if len(vectors) != len(articles) or any(len(vector) != policy["dimensions"] for vector in vectors):
    sys.exit(f"Expected {len(articles)} vectors of {policy['dimensions']} numbers. Nothing was saved.")

for article, vector in zip(articles, vectors):
    container.upsert_item({**article, "embedding": vector})
    # The embedding is stored as a JSON array of numbers, never as a Base64 string.
    print(f"stored {article['id']}: {article['content']} ({type(vector).__name__} of {len(vector)} numbers)")
