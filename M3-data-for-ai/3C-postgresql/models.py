"""The model calls this section needs: embed() for embeddings, client for chat.

With EMBEDDING_DEPLOYMENT set, embed() calls your Azure OpenAI embedding deployment,
signed in with Microsoft Entra. Without it, embed() reads the vector for that exact
text from data/embeddings.json, which make-fixture.py writes once.
"""
import json
import os
from pathlib import Path

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

DATA = Path(__file__).parent / "data"
client = None
if os.environ.get("EMBEDDING_DEPLOYMENT") or os.environ.get("CHAT_DEPLOYMENT"):
    client = OpenAI(
        base_url=os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/",
        api_key=get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default"),
    )


def load_json(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def document_text(doc):
    """The text that is embedded for a document."""
    return f"{doc['title']}. {doc['content']}"


def embed(text):
    if os.environ.get("EMBEDDING_DEPLOYMENT"):
        return client.embeddings.create(model=os.environ["EMBEDDING_DEPLOYMENT"], input=text).data[0].embedding
    if not (DATA / "embeddings.json").exists():
        raise SystemExit("Set EMBEDDING_DEPLOYMENT in .env (see .env.example), or run make-fixture.py once to write data/embeddings.json.")
    vectors = load_json("embeddings.json")["vectors"]
    if text not in vectors:
        raise SystemExit("No embedding for this text in data/embeddings.json. Set EMBEDDING_DEPLOYMENT to embed new text.")
    return vectors[text]


def to_pgvector(vector):
    """pgvector reads a vector from text like [0.1,0.2,0.3]."""
    return "[" + ",".join(str(x) for x in vector) + "]"
