"""Insert, read, update and delete rows in the documents table.

Shows: parameterized SQL (%s), what an f-string does with the same input, a jsonb containment query, a filter on a
       typed date column, and RETURNING.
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

    # The same user input, two ways. The f-string puts the text into the SQL, so the quote ends the string and
    # OR '1'='1' becomes part of the query. With %s the SQL text never changes: the driver sends the value separately.
    user_input = "Password reset' OR '1'='1"
    unsafe = conn.execute(f"SELECT count(*) FROM documents WHERE title = '{user_input}'").fetchone()[0]  # never do this
    safe = conn.execute("SELECT count(*) FROM documents WHERE title = %s", (user_input,)).fetchone()[0]
    print(f"f-string: {unsafe} rows | parameterized: {safe} rows")
    # The values go in as a tuple. A tuple of one value needs the comma after it: (doc_id,) is a tuple, (doc_id) is not.
    title = conn.execute("SELECT title FROM documents WHERE id = %s", (1,)).fetchone()[0]
    print("Document 1 by parameter:", title)

    # created_at is a timestamptz, so a date range is a real comparison, and the date index can serve it.
    recent = conn.execute("SELECT count(*) FROM documents WHERE created_at >= now() - interval '1 day'").fetchone()[0]
    print("Documents created in the last day:", recent)

    # Update and delete, on a temporary row so the sample data stays as it was.
    conn.execute("INSERT INTO documents (id, title, category, content) VALUES (%s, %s, %s, %s)", (100, "Draft", "Account", "Work in progress."))
    updated = conn.execute("UPDATE documents SET title = %s WHERE id = %s RETURNING id, title", ("Draft, reviewed", 100)).fetchone()
    print("Updated:", updated)
    deleted = conn.execute("DELETE FROM documents WHERE id = %s RETURNING id", (100,)).fetchone()
    print("Deleted:", deleted)
    print("Documents left:", conn.execute("SELECT count(*) FROM documents").fetchone()[0])
