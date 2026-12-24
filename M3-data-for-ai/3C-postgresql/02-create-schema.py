"""Create the documents table, bulk load the sample documents, then build the indexes, and show what exists.

Shows: data types, a jsonb column, a bulk load with COPY, and a B-tree index and a GIN index built after the load.
Needs: the server from the first lab, and .env set (see .env.example).
Run:   python 02-create-schema.py
"""
from pathlib import Path

from psycopg.types.json import Jsonb

from db import connect
from models import load_json

schema = Path(__file__).with_name("02-schema.sql").read_text(encoding="utf-8")
indexes = Path(__file__).with_name("02-indexes.sql").read_text(encoding="utf-8")

with connect() as conn:
    conn.execute(schema)
    print("1. table ready (created if it was missing)")

    # Bulk load with COPY: one stream of rows, not one INSERT each. The table has no secondary index yet, so the load does
    # not have to maintain any while it runs.
    if conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 0:
        with conn.cursor() as cur, cur.copy(
            "COPY documents (id, title, category, language, content, metadata) FROM STDIN"
        ) as copy:
            for d in load_json("documents.json"):
                copy.write_row((d["id"], d["title"], d["category"], d["language"], d["content"], Jsonb(d["metadata"])))
        print("2. 15 documents bulk loaded with COPY")
    else:
        print("2. the table already has rows: no load")

    conn.execute(indexes)
    print("3. indexes created after the load")

    print("Columns of documents:")
    columns = conn.execute(
        "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
        "WHERE table_name = %s ORDER BY ordinal_position",
        ("documents",),
    )
    for name, data_type, nullable in columns:
        print(f"  {name:<12} {data_type:<26} nullable: {nullable}")

    print("Indexes on documents:")
    for (definition,) in conn.execute("SELECT indexdef FROM pg_indexes WHERE tablename = %s ORDER BY indexname", ("documents",)):
        print(f"  {definition}")
