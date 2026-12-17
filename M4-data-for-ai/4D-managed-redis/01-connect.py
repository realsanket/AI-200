"""Connect to Azure Managed Redis from Python, signed in with Microsoft Entra.

Shows: no access key. redis-entraid gets a token through DefaultAzureCredential and sends it
to Redis as the password, then PING and a SET/GET prove the connection.
Needs: the cache running, you added as a Redis user on it, `az login` done, and REDIS_HOST in .env.
Run:   python 01-connect.py
"""
import os

import redis
from dotenv import load_dotenv
from redis_entraid.cred_provider import create_from_default_azure_credential

load_dotenv()

credential_provider = create_from_default_azure_credential(("https://redis.azure.com/.default",))

r = redis.Redis(
    host=os.environ["REDIS_HOST"],
    port=10000,  # Azure Managed Redis listens on 10000, not the 6380 of Azure Cache for Redis
    ssl=True,  # Microsoft Entra sign-in works over TLS only
    decode_responses=True,  # return text instead of bytes
    credential_provider=credential_provider,
    socket_timeout=10,
    socket_connect_timeout=10,
)

print("PING:", r.ping())
r.set("Message", "Hello from Azure Managed Redis!", ex=60)
print("GET:", r.get("Message"))
print("TTL:", r.ttl("Message"), "seconds left")
r.delete("Message")
r.close()
