"""Compare direct connections (port 5432) with connections through PgBouncer (port 6432).

Shows: the time to open connections, and how many PostgreSQL server connections stay open
while many clients are connected and idle. Only the port changes between the two runs.
Needs: a General Purpose or Memory Optimized server with pgbouncer.enabled set to true.
Run:   python 08-pooling.py          (CLIENTS=100 python 08-pooling.py for another number of clients)
"""
import os
import sys
from time import perf_counter

import psycopg

from db import connect, get_token

CLIENTS = int(os.environ.get("CLIENTS", "50"))
token = get_token()  # one token for the whole run, so signing in is not part of the timing


def measure(port, monitor):
    # 1. Open, use and close a connection, again and again.
    start = perf_counter()
    for _ in range(CLIENTS):
        with connect(port, token, autocommit=True) as conn:
            conn.execute("SELECT 1")
    seconds = perf_counter() - start
    print(f"  {CLIENTS} connections, one after another: {seconds:.2f} s ({seconds / CLIENTS * 1000:.0f} ms each)")

    # 2. Keep many clients connected and idle, and count the server connections they hold.
    clients = [connect(port, token, autocommit=True) for _ in range(CLIENTS)]
    for conn in clients:
        conn.execute("SELECT 1")
    held = monitor.execute(
        "SELECT count(*) FROM pg_stat_activity WHERE backend_type = %s AND usename = current_user AND pid <> pg_backend_pid()",
        ("client backend",),
    ).fetchone()[0]
    print(f"  {CLIENTS} idle clients connected; server connections open for this user: {held}")
    for conn in clients:
        conn.close()


# The monitor always connects directly, because it asks PostgreSQL itself what is open.
with connect(token=token, autocommit=True) as monitor:
    for port, label in ((5432, "direct to PostgreSQL"), (6432, "through PgBouncer")):
        print(f"\nPort {port}: {label}")
        try:
            measure(port, monitor)
        except psycopg.OperationalError as error:
            sys.exit(f"{error}\nFor port 6432: is pgbouncer.enabled true, on a General Purpose or Memory Optimized server?")
