"""Write data/embeddings.json: one embedding for every document and every sample question.

Run this once, with an embedding deployment, if you want to follow the labs
without a deployment afterwards. The scripts read the file when EMBEDDING_DEPLOYMENT is not set.
Needs: AZURE_OPENAI_ENDPOINT and EMBEDDING_DEPLOYMENT in .env, and the
Cognitive Services OpenAI User role on the resource.
Run:   python make-fixture.py
"""
import json
import os

from models import DATA, document_text, embed, load_json

deployment = os.environ["EMBEDDING_DEPLOYMENT"]
texts = [document_text(doc) for doc in load_json("documents.json")]
texts += [item["question"] for item in load_json("questions.json")]

vectors = {text: embed(text) for text in texts}
dimensions = len(next(iter(vectors.values())))

fixture = {"deployment": deployment, "dimensions": dimensions, "vectors": vectors}
(DATA / "embeddings.json").write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
print(f"Wrote data/embeddings.json: {len(vectors)} embeddings, {dimensions} dimensions each")
