"""A tiny web app that already runs: its page says whether the AI_API_KEY setting is configured.

It never shows the value. If App Service could not resolve a Key Vault reference, the setting holds the
reference text itself, and the page says so.
"""
import os

from flask import Flask

app = Flask(__name__)


@app.get("/")
def home():
    value = os.environ.get("AI_API_KEY", "")
    if not value:
        status = "AI_API_KEY is not configured."
    elif value.startswith("@Microsoft.KeyVault("):
        status = "AI_API_KEY is set, but it is still the reference text: App Service did not resolve it."
    else:
        status = "AI_API_KEY is configured."
    return f"<p>{status}</p>"
