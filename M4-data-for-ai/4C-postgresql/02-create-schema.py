"""Create the documents table and its indexes from 02-schema.sql, then show what exists.

Shows: data types, a jsonb column, a B-tree index and a GIN index.
Needs: the server from the first lab, and .env set (see .env.example).
Run:   python 02-create-schema.py
"""
from pathlib import Path

from db import connect

schema = Path(__file__).with_name("02-schema.sql").read_text(encoding="utf-8")

with connect() as conn:
    conn.execute(schema)

    print("Columns of documents:")
    columns = conn.execute(
        "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
        "WHERE table_name = %s ORDER BY ordinal_position",
        ("documents",),
    )
    for name, data_type, nullable in columns:
        print(f"  {name:<12} {data_type:<26} nullable: {nullable}")

    print("Indexes on documents:")
    for (definition,) in conn.execute("SELECT indexdef FROM pg_indexes WHERE tablename = %s", ("documents",)):
        print(f"  {definition}")
