"""One connection to the server, signed in with Microsoft Entra.

Every script from 02 on imports connect() from here. It is the same code that
01-connect.py walks through step by step.
"""
import os

import psycopg
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()

TOKEN_SCOPE = "https://ossrdbms-aad.database.windows.net/.default"


def get_token():
    return DefaultAzureCredential().get_token(TOKEN_SCOPE).token


def connect(port=5432, token=None, **options):
    """Open a connection. The Entra token is the password (it lives for a short time)."""
    return psycopg.connect(
        host=os.environ["PGHOST"],
        port=port,
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=token or get_token(),
        sslmode="require",
        connect_timeout=10,
        prepare_threshold=None,  # no server-side prepared statements: PgBouncer in transaction mode does not keep them
        **options,
    )
