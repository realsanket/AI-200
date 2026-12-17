"""Embed each support article and store it in Cosmos DB next to its text.

Shows:  one embeddings request for all the articles, then upsert_item with the vector in the `embedding` property
        (the path the container's vector policy names).
Needs:  the vector container from 02-create-vector-container.py, `az login`, the Cosmos DB data role (setup.sh gave it
        to you), and a .env file. With AZURE_OPENAI_ENDPOINT set, the vectors come from your deployment; empty, they
        come from data/embeddings.json (made once by make-fixture.py).
Run:    python 03-store-embeddings.py
"""
import json
import math
import os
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
    entries = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in entries] != list(range(len(articles))):
        raise ValueError("Embedding response indices do not match the input articles")
    vectors = [item.embedding for item in entries]
else:
    print("AZURE_OPENAI_ENDPOINT is empty: using the saved embeddings in data/embeddings.json")
    fixture = json.loads((data / "embeddings.json").read_text())  # run make-fixture.py once to create it
    vectors = [fixture["articles"][article["id"]] for article in articles]

client = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=DefaultAzureCredential())
container = client.get_database_client(os.environ["COSMOS_DATABASE"]).get_container_client(
    os.environ["COSMOS_CONTAINER"]
)

properties = container.read()
embedding_policies = properties.get("vectorEmbeddingPolicy", {}).get("vectorEmbeddings", [])
policy = next((entry for entry in embedding_policies if entry["path"] == "/embedding"), None)
if policy is None:
    raise ValueError("The container has no vector policy for /embedding")
if len(vectors) != len(articles):
    raise ValueError("Expected one embedding per article")
for article, vector in zip(articles, vectors):
    if not isinstance(vector, list) or len(vector) != policy["dimensions"] or not all(
        type(number) in (int, float) and math.isfinite(number) for number in vector
    ):
        raise ValueError(f"Invalid vector for {article['id']}: expected {policy['dimensions']} finite numbers")

# Validate the complete batch before writing any of it. Equal dimensions alone do not prove model compatibility.
for article, vector in zip(articles, vectors):
    container.upsert_item({**article, "embedding": vector})
    # The embedding is stored as a JSON array of numbers, never as a Base64 string.
    print(f"stored {article['id']}: {article['content']} ({type(vector).__name__} of {len(vector)} numbers)")
