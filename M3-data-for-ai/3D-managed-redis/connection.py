"""One connection to the cache, signed in with Microsoft Entra.

Every script from 02 on imports connect() from here. It is the same code that
01-connect.py walks through step by step.
"""
import os

import redis
from dotenv import load_dotenv
from redis_entraid.cred_provider import create_from_default_azure_credential

load_dotenv()


def connect():
    """The credential provider asks Microsoft Entra for a token and renews it before it expires."""
    return redis.Redis(
        host=os.environ["REDIS_HOST"],
        port=int(os.environ.get("REDIS_PORT", "10000")),
        ssl=True,
        decode_responses=True,
        credential_provider=create_from_default_azure_credential(("https://redis.azure.com/.default",)),
        socket_timeout=10,
        socket_connect_timeout=10,
    )
