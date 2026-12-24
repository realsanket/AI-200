"""Compare direct connections (port 5432) with connections through PgBouncer (port 6432), then an application pool.

Shows: the time to open connections, how many PostgreSQL server connections stay open while many clients are connected
and idle, and a pool in the application (psycopg_pool) that reuses a few connections for many threads.
Needs: a General Purpose or Memory Optimized server with pgbouncer.enabled set to true.
Run:   python 08-pooling.py          (CLIENTS=100 python 08-pooling.py for another number of clients)
"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

import psycopg
from psycopg_pool import ConnectionPool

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


def pool_demo(monitor, port):
    """An application-side pool: CLIENTS threads share at most POOL_MAX connections."""
    POOL_MAX = 10

    def one_request(pool):
        with pool.connection() as conn:  # borrows a connection and gives it back at the end of the block
            conn.execute("SELECT pg_sleep(0.05)")
            return id(conn)  # which pooled connection served this request

    # The pool opens its connections itself, so it is given the same settings that connect() uses. The token is
    # valid for a while (about an hour); a long-running service would also refresh it, which this short run does not need.
    conninfo = psycopg.conninfo.make_conninfo(
        host=os.environ["PGHOST"], port=port, dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
        password=token, sslmode="require", connect_timeout=10,
    )
    start = perf_counter()
    with ConnectionPool(
        conninfo, min_size=2, max_size=POOL_MAX, kwargs={"autocommit": True, "prepare_threshold": None}
    ) as pool:
        with ThreadPoolExecutor(max_workers=CLIENTS) as threads:
            used = list(threads.map(lambda _: one_request(pool), range(CLIENTS)))
    seconds = perf_counter() - start
    print(f"  {CLIENTS} threads, a pool with max_size={POOL_MAX}: {seconds:.2f} s")
    print(f"  {CLIENTS} requests were served by {len(set(used))} pooled connections (never more than {POOL_MAX})")
    limit = monitor.execute("SHOW max_connections").fetchone()[0]
    reserved = monitor.execute(
        "SELECT sum(setting::int) FROM pg_settings WHERE name IN ('reserved_connections', 'superuser_reserved_connections')"
    ).fetchone()[0]
    print(f"  The server's max_connections is {limit}, and {reserved} of them are reserved.")
    print(f"  For pools that connect directly to port 5432: replicas x pool max_size must stay below {int(limit) - reserved}.")


# The monitor always connects directly, because it asks PostgreSQL itself what is open.
with connect(token=token, autocommit=True) as monitor:
    for port, label in ((5432, "direct to PostgreSQL"), (6432, "through PgBouncer")):
        print(f"\nPort {port}: {label}")
        try:
            measure(port, monitor)
        except psycopg.OperationalError as error:
            sys.exit(f"{error}\nFor port 6432: is pgbouncer.enabled true, on a General Purpose or Memory Optimized server? In session mode, are there more clients than pgbouncer.default_pool_size?")
    print("\nA pool in the application, through PgBouncer")
    pool_demo(monitor, 6432)
