"""Store an embedding with each document, then search by meaning.

Shows: embeddings stored next to their rows, and a nearest-neighbor query with the cosine
distance operator <=> (smaller means closer).
Needs: the vector column from 04-pgvector.py, and an embedding deployment or data/embeddings.json.
Run:   python 05-store-and-search.py
       python 05-store-and-search.py "your own question"   (needs EMBEDDING_DEPLOYMENT)
"""
import sys

from db import connect
from models import document_text, embed, load_json, to_pgvector

documents = load_json("documents.json")
question = sys.argv[1] if len(sys.argv) > 1 else load_json("questions.json")[0]["question"]

with connect() as conn:
    for doc in documents:
        vector = to_pgvector(embed(document_text(doc)))
        conn.execute("UPDATE documents SET embedding = %s::vector WHERE id = %s", (vector, doc["id"]))
    print(f"Stored {len(documents)} embeddings")

    print(f"\nQuestion: {question}")
    nearest = conn.execute(
        "SELECT id, title, embedding <=> %(q)s::vector AS distance FROM documents "
        "ORDER BY embedding <=> %(q)s::vector LIMIT 3",
        {"q": to_pgvector(embed(question))},
    )
    for doc_id, title, distance in nearest:
        print(f"  distance {distance:.3f}  {doc_id}  {title}")
