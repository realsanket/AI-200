"""Insert, read, update and delete rows in the documents table.

Shows: parameterized SQL (%s), a jsonb containment query, and RETURNING.
Needs: the table from 02-create-schema.py.
Run:   python 03-crud.py
"""
from psycopg.types.json import Jsonb

from db import connect
from models import load_json

documents = load_json("documents.json")

with connect() as conn:
    # Insert: all the sample documents. ON CONFLICT lets you run the script again.
    rows = [(d["id"], d["title"], d["category"], d["language"], d["content"], Jsonb(d["metadata"])) for d in documents]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO documents (id, title, category, language, content, metadata) VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title, category = EXCLUDED.category, "
            "language = EXCLUDED.language, content = EXCLUDED.content, metadata = EXCLUDED.metadata",
            rows,
        )
    print(f"Inserted {len(rows)} documents")

    # Read: a filter on ordinary columns, then a filter inside the jsonb column.
    print("Billing documents in English:")
    for doc_id, title in conn.execute("SELECT id, title FROM documents WHERE category = %s AND language = %s ORDER BY id", ("Billing", "en")):
        print(f"  {doc_id}  {title}")
    print("Documents tagged invoice:")
    for doc_id, title in conn.execute("SELECT id, title FROM documents WHERE metadata @> %s ORDER BY id", (Jsonb({"tags": ["invoice"]}),)):
        print(f"  {doc_id}  {title}")

    # Update and delete, on a temporary row so the sample data stays as it was.
    conn.execute("INSERT INTO documents (id, title, category, content) VALUES (%s, %s, %s, %s)", (100, "Draft", "Account", "Work in progress."))
    updated = conn.execute("UPDATE documents SET title = %s WHERE id = %s RETURNING id, title", ("Draft, reviewed", 100)).fetchone()
    print("Updated:", updated)
    deleted = conn.execute("DELETE FROM documents WHERE id = %s RETURNING id", (100,)).fetchone()
    print("Deleted:", deleted)
    print("Documents left:", conn.execute("SELECT count(*) FROM documents").fetchone()[0])
