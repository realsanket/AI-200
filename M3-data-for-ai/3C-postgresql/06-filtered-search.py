"""Retrieve documents with a metadata filter and a distance threshold: the retrieval half of RAG.

Shows: the HNSW index is built first, after the documents and their embeddings are loaded. Rows must match category and
language (equality, not LIKE) and be close enough to the question. No model is asked for an answer here: 06-rag.py does that.
Needs: the embeddings from 05-store-and-search.py.
Run:   python 06-filtered-search.py
"""
from db import connect
from models import embed, load_json, to_pgvector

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
            print("  Nothing close enough.")
