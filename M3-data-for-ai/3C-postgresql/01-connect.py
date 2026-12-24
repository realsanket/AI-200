"""Connect to Azure Database for PostgreSQL from Python, signed in with Microsoft Entra.

Shows: a Microsoft Entra token is the password, and the server answers over TLS.
Needs: the server running, your IP allowed by its firewall, `az login` done,
and PGHOST, PGDATABASE and PGUSER in .env (see .env.example).
Run:   python 01-connect.py
"""
import os

import psycopg
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()

credential = DefaultAzureCredential()
token = credential.get_token("https://ossrdbms-aad.database.windows.net/.default")
print(f"Got a Microsoft Entra token ({len(token.token)} characters). It goes where the password goes.")

with psycopg.connect(
    host=os.environ["PGHOST"],
    dbname=os.environ["PGDATABASE"],
    user=os.environ["PGUSER"],
    password=token.token,
    sslmode="require",  # TLS is always on; Learn recommends verify-full for production
    connect_timeout=10,  # a firewall block fails in seconds, not minutes
) as conn:
    print(conn.execute("SELECT version()").fetchone()[0])
    encrypted = conn.execute("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()").fetchone()[0]
    print("This connection is encrypted:", encrypted)
    # %s is a placeholder the driver fills in. Never build SQL with an f-string.
    databases = conn.execute("SELECT datname FROM pg_database WHERE datname = %s", ("postgres",)).fetchall()
    print("Database found:", databases[0][0])
