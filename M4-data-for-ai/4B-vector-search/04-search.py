"""Semantic search: embed the question, then ask Cosmos DB for the nearest articles.

Shows:  VectorDistance in SELECT (the score) and in ORDER BY (the ranking), TOP K to keep the best K, and the question
        embedded with the same model as the articles. The words of the question do not have to appear in the article.
        ORDER BY ranks, TOP cuts: --k 5 returns the top five, and --no-top runs the same query without TOP to compare
        the request charge.
Needs:  the stored articles from 03-store-embeddings.py, `az login`, the Cosmos DB data role, and a .env file. With
        AZURE_OPENAI_ENDPOINT set, the question is embedded by your deployment; empty, its vector comes from
        data/embeddings.json (made once by make-fixture.py), which holds only the default question.
Run:    python 04-search.py ["your question"] [--k 5] [--no-top]
"""
import argparse
import json
import os
import sys
from pathlib import Path

from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
parser = argparse.ArgumentParser()
parser.add_argument("question", nargs="*")
parser.add_argument("--k", type=int, default=3, help="how many nearest articles to return (the course has five)")
parser.add_argument("--no-top", action="store_true", help="run the query without TOP, to compare the request charge")
args = parser.parse_args()
question = " ".join(args.question) or "Forgot my login password"
K = args.k
if K < 1:
    parser.error("--k must be a positive integer")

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
# ORDER BY ranks the articles by distance; TOP cuts the ranked list to the best K. Without TOP the query returns
# every article, which can increase RU cost.
top = "" if args.no_top else "TOP @k "
results = container.query_items(
    query=f"SELECT {top}c.id, c.content, VectorDistance(c.embedding, @embedding) AS score "
    "FROM c ORDER BY VectorDistance(c.embedding, @embedding)",
    parameters=([] if args.no_top else [{"name": "@k", "value": K}]) + [{"name": "@embedding", "value": embedding}],
    enable_cross_partition_query=True,
)

print(f"Question: {question}\n")
rank = 0
total_ru = 0.0
for page in results.by_page():
    for item in page:
        rank += 1
        print(f"{rank}. {item['score']:.4f}  {item['id']}  {item['content']}")
    # As in 4A's measurement lab, sum the reported charge for each response page.
    total_ru += float(container.client_connection.last_response_headers["x-ms-request-charge"])

print(f"\nRequest charge: {total_ru:.2f} RU")
