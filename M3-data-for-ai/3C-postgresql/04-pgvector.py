"""Turn on pgvector and add a vector column to the documents table.

Shows: the allow list (azure.extensions), CREATE EXTENSION vector, and a vector(n) column.
Needs: `vector` allowed on the server first (the README has the az command), and the table
from 02-create-schema.py.
Run:   python 04-pgvector.py
"""
import sys

import psycopg
from psycopg import sql

from db import connect
from models import document_text, embed, load_json

# The column's size must match the embedding model's output, so ask the model once.
dimensions = len(embed(document_text(load_json("documents.json")[0])))

with connect() as conn:
    print("Allowed extensions (azure.extensions):", conn.execute("SHOW azure.extensions").fetchone()[0])
    try:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    except psycopg.Error as error:
        sys.exit(f"{error}\nAllow the extension first: az postgres flexible-server parameter set --name azure.extensions --value vector")

    version = conn.execute("SELECT extversion FROM pg_extension WHERE extname = %s", ("vector",)).fetchone()[0]
    print("Extension vector, version", version)

    conn.execute(sql.SQL("ALTER TABLE documents ADD COLUMN IF NOT EXISTS embedding vector({})").format(sql.Literal(dimensions)))
    column_type = conn.execute(
        "SELECT format_type(atttypid, atttypmod) FROM pg_attribute WHERE attrelid = %s::regclass AND attname = %s",
        ("documents", "embedding"),
    ).fetchone()[0]
    print("documents.embedding is", column_type)
