"""Read the query plan of a vector search before and after an HNSW index.

Shows: EXPLAIN ANALYZE, how an index changes the plan, table and index sizes, and the memory settings.
Needs: the embeddings stored by 05-store-and-search.py.
Run:   python 07-explain.py
Note:  ANALYZE really runs the query. The sample table is tiny, so PostgreSQL may keep scanning the
       table even with an index; the third plan switches sequential scans off to show the index being used.
"""
import re

import psycopg

from db import connect
from models import embed, load_json, to_pgvector

vector = to_pgvector(embed(load_json("questions.json")[0]["question"]))
QUERY = "EXPLAIN (ANALYZE, BUFFERS) SELECT id FROM documents ORDER BY embedding <=> %s::vector LIMIT 3"


def show_plan(conn, title):
    print(f"\n{title}")
    # A client-side cursor puts the vector into the SQL text, so the plan is for this exact query.
    with psycopg.ClientCursor(conn) as cur:
        for (line,) in cur.execute(QUERY, (vector,)):
            print("  " + re.sub(r"'\[[^\]]*\]'", "'[...]'", line))  # do not print all the numbers of the vector


with connect() as conn:
    conn.execute("DROP INDEX IF EXISTS documents_embedding_hnsw_idx")
    conn.execute("ANALYZE documents")  # fresh statistics so the planner's row counts are right
    show_plan(conn, "1. No vector index: an exact search reads every row")

    conn.execute(
        "CREATE INDEX documents_embedding_hnsw_idx ON documents "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )
    conn.execute("ANALYZE documents")
    show_plan(conn, "2. With the HNSW index: the planner chooses by cost")

    conn.execute("SET LOCAL enable_seqscan = off")  # this transaction only: a lab trick, not a habit
    show_plan(conn, "3. Sequential scans off for this transaction")

    table, indexes, total = conn.execute(
        "SELECT pg_size_pretty(pg_relation_size('documents')), pg_size_pretty(pg_indexes_size('documents')), "
        "pg_size_pretty(pg_total_relation_size('documents'))"
    ).fetchone()
    print(f"\nStorage: table {table}, indexes {indexes}, total {total}")

    print("Memory and search settings:")
    for name in ("shared_buffers", "work_mem", "maintenance_work_mem", "hnsw.ef_search"):
        print(f"  {name} = {conn.execute('SELECT current_setting(%s)', (name,)).fetchone()[0]}")
