"""Turn one piece of text into an embedding and look at it.

Shows:  the embeddings call to your model deployment, signed in with Microsoft Entra (no API key), and what comes
        back: a list of numbers whose length depends on the model.
Needs:  an embedding model deployment, `az login`, and a role that allows calling it (see the README), and a .env
        file with AZURE_OPENAI_ENDPOINT and EMBEDDING_DEPLOYMENT (copy .env.example).
Run:    python 01-embed-one.py ["some text"]
"""
import os
import sys

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
text = " ".join(sys.argv[1:]) or "How to reset your password"

# api_key takes a function that returns a Microsoft Entra token, not a key. The base URL ends with /openai/v1/.
token_provider = get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")
client = OpenAI(base_url=os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/", api_key=token_provider)

# `model` is the name of YOUR deployment, not the name of the model.
response = client.embeddings.create(model=os.environ["EMBEDDING_DEPLOYMENT"], input=text)
embedding = response.data[0].embedding

print("text      :", text)
print("model     :", response.model)
print("length    :", len(embedding), "numbers")
print("first five:", [round(number, 4) for number in embedding[:5]])
print("tokens    :", response.usage.total_tokens)
