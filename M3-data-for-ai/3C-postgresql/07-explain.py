"""Read the query plan of a vector search before and after an HNSW index, then measure it.

Shows: EXPLAIN ANALYZE, how an index changes the plan, a plan with a metadata filter and the B-tree on it, table and index
       sizes, the memory settings, the cache hit ratio, and the P95 and P99 latency of the same query repeated.
Needs: the embeddings stored by 05-store-and-search.py.
Run:   python 07-explain.py          (RUNS=200 python 07-explain.py for another number of repetitions)
       ONLY_MEASURE=1 python 07-explain.py leaves the index as it is: plans 1 and 2 are skipped, nothing is dropped or built.
Note:  ANALYZE really runs the query. The sample table is tiny, so PostgreSQL may keep scanning the
       table even with an index; the third plan switches sequential scans off to show the index being used.
       The table fits in memory whatever the settings are, so the numbers show the method of measuring, not a memory problem.
"""
import os
import re
import statistics
from time import perf_counter

import psycopg

from db import connect
from models import embed, load_json, to_pgvector

vector = to_pgvector(embed(load_json("questions.json")[0]["question"]))
QUERY = "EXPLAIN (ANALYZE, BUFFERS) SELECT id FROM documents ORDER BY embedding <=> %s::vector LIMIT 3"


# Dropping and building the index locks the table. ONLY_MEASURE=1 is for measuring the same search again without that.
ONLY_MEASURE = os.environ.get("ONLY_MEASURE") == "1"


def show_plan(conn, title):
    print(f"\n{title}")
    # A client-side cursor puts the vector into the SQL text, so the plan is for this exact query.
    with psycopg.ClientCursor(conn) as cur:
        for (line,) in cur.execute(QUERY, (vector,)):
            print("  " + re.sub(r"'\[[^\]]*\]'", "'[...]'", line))  # do not print all the numbers of the vector


with connect() as conn:
    if not ONLY_MEASURE:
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

    # A metadata filter before the ranking. The B-tree on (category, language) is what narrows the rows to rank; the plan
    # names the index it used. Sequential scans are still off for this transaction.
    FILTERED = (
        "EXPLAIN (ANALYZE, BUFFERS) SELECT id FROM documents WHERE category = 'Security' AND language = 'en' "
        "ORDER BY embedding <=> %s::vector LIMIT 3"
    )
    print("\n4. A metadata filter before the ranking")
    with psycopg.ClientCursor(conn) as cur:
        for (line,) in cur.execute(FILTERED, (vector,)):
            print("  " + re.sub(r"'\[[^\]]*\]'", "'[...]'", line))
    print("\n   The filter alone, to see the B-tree")
    for (line,) in conn.execute(
        "EXPLAIN SELECT id FROM documents WHERE category = 'Security' AND language = 'en'"
    ):
        print("  " + line)

    table, indexes, total = conn.execute(
        "SELECT pg_size_pretty(pg_relation_size('documents')), pg_size_pretty(pg_indexes_size('documents')), "
        "pg_size_pretty(pg_total_relation_size('documents'))"
    ).fetchone()
    print(f"\nStorage: table {table}, indexes {indexes}, total {total}")

    print("Memory and search settings:")
    for name in ("shared_buffers", "work_mem", "maintenance_work_mem", "hnsw.ef_search"):
        print(f"  {name} = {conn.execute('SELECT current_setting(%s)', (name,)).fetchone()[0]}")

    # The cache hit ratio: the share of block reads PostgreSQL found in memory (shared_buffers). A block that was not there may
    # still come from the operating system's cache. The counters cover the whole database since statistics were last reset, and
    # not yet this script's own open transaction.
    hit, read = conn.execute(
        "SELECT blks_hit, blks_read FROM pg_stat_database WHERE datname = current_database()"
    ).fetchone()
    ratio = 100 * hit / (hit + read) if hit + read else 0
    print(f"Cache hit ratio: {ratio:.2f} % ({hit} blocks found in memory, {read} read from outside shared_buffers)")

    # P95 and P99: the same query, repeated. The fixed workload is what makes a before and an after comparable.
    RUNS = int(os.environ.get("RUNS", "50"))
    timings = []
    for _ in range(RUNS):
        start = perf_counter()
        conn.execute("SELECT id FROM documents ORDER BY embedding <=> %s::vector LIMIT 3", (vector,)).fetchall()
        timings.append((perf_counter() - start) * 1000)
    cuts = statistics.quantiles(timings, n=100)  # 99 cut points: cuts[94] is the 95th percentile, cuts[98] the 99th
    print(f"{RUNS} runs of the same query: P50 {statistics.median(timings):.1f} ms, P95 {cuts[94]:.1f} ms, P99 {cuts[98]:.1f} ms")
    print("(The time includes the network to the server, the same before and after a change. Sequential scans are still off.)")
