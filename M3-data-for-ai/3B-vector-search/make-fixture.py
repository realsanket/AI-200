"""Save the embeddings of the support articles and of the search question to data/embeddings.json.

Shows:  one embeddings request for many texts. The saved file lets 03-store-embeddings.py and 04-search.py run
        without a model deployment (leave AZURE_OPENAI_ENDPOINT empty in .env), for example in a class where
        nobody deploys a model. The file holds exactly what your deployment returned; nothing is made up.
Needs:  an embedding model deployment (the lab "Deploy an embedding model in Microsoft Foundry and generate our first embedding"), `az login`, a role
        that allows calling it, and a .env file with AZURE_OPENAI_ENDPOINT and EMBEDDING_DEPLOYMENT.
Run:    python make-fixture.py
"""
import json
import os
from pathlib import Path

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
data = Path(__file__).parent / "data"
articles = json.loads((data / "articles.json").read_text())
question = "Forgot my login password"  # the question 04-search.py asks by default

token_provider = get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")
client = OpenAI(base_url=os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/", api_key=token_provider)

texts = [article["content"] for article in articles] + [question]
response = client.embeddings.create(model=os.environ["EMBEDDING_DEPLOYMENT"], input=texts)
vectors = [item.embedding for item in sorted(response.data, key=lambda item: item.index)]

fixture = {
    "model": response.model,  # the vectors only match vectors from the same model
    "dimensions": len(vectors[0]),
    "articles": {article["id"]: vector for article, vector in zip(articles, vectors)},
    "queries": {question: vectors[-1]},
}
(data / "embeddings.json").write_text(json.dumps(fixture, separators=(",", ":")))
print(f"Saved {len(vectors)} embeddings of {fixture['dimensions']} numbers from {fixture['model']} to data/embeddings.json")
