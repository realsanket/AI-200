"""Retrieve documents with a metadata filter and a distance threshold, then answer from them.

Shows: the retrieval half of RAG. The HNSW index is built first, after the documents and their embeddings are loaded.
Rows must match category and language (equality, not LIKE), be close enough to the question, and only those go to the
model. A question with no close document never reaches it.
Needs: the embeddings from 05-store-and-search.py. CHAT_DEPLOYMENT in .env turns on the answer;
without it the script prints the prompt it would send.
Run:   python 06-rag.py
"""
import os

from db import connect
from models import client, embed, load_json, to_pgvector

# Cosine distance. Learn: for OpenAI embeddings, thresholds typically fall between 0.3 (strict)
# and 0.6 (lenient). Read the distances this script prints and adjust.
MAX_DISTANCE = 0.6

with connect() as conn:
    # Build the vector index after the load: the table already holds its rows and embeddings. HNSW can be built on an empty
    # table too, but loading first and indexing after is faster than maintaining the index row by row.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS documents_embedding_hnsw_idx ON documents "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )
    print("HNSW index created after the load")

    for item in load_json("questions.json"):
        print(f"\nQuestion: {item['question']}  [{item['category']}, {item['language']}]")
        documents = conn.execute(
            "SELECT id, title, content, embedding <=> %(q)s::vector AS distance FROM documents "
            "WHERE category = %(category)s AND language = %(language)s "
            "AND embedding <=> %(q)s::vector < %(max)s "
            "ORDER BY embedding <=> %(q)s::vector LIMIT 3",
            {"q": to_pgvector(embed(item["question"])), "category": item["category"], "language": item["language"], "max": MAX_DISTANCE},
        ).fetchall()
        for doc_id, title, _, distance in documents:
            print(f"  retrieved {doc_id} {title} (distance {distance:.3f})")
        if not documents:
            print("  Nothing close enough. The model is not called.")
            continue

        context = "\n".join(f"[{doc_id}] {title}: {content}" for doc_id, title, content, _ in documents)
        messages = [
            {"role": "system", "content": "Answer only from the documents below, in two sentences. "
             "Cite the ids of the documents you used. If the answer is not in them, say you don't know.\n\n" + context},
            {"role": "user", "content": item["question"]},
        ]
        if os.environ.get("CHAT_DEPLOYMENT"):
            answer = client.chat.completions.create(model=os.environ["CHAT_DEPLOYMENT"], messages=messages)
            print("  Answer:", answer.choices[0].message.content)
        else:
            print("  CHAT_DEPLOYMENT is not set. The prompt that would be sent:\n", messages[0]["content"])
