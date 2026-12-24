"""SketchCart's web app, already running. Its shopping assistant needs one API key. It has two pages.

/        says whether the AI_API_KEY setting is configured (and AI_API_KEY_PINNED, MODEL_VERSION when they exist).
         It never shows a secret's value. If App Service could not resolve a Key Vault reference, the setting
         holds the reference text itself, and the page says so.
/secret  reads the secret from Key Vault with the SDK, signing in as the web app's own identity.
         It needs the KEY_VAULT_NAME and SECRET_NAME app settings, and a role that reads secrets on the vault.
"""
import os

from azure.core.exceptions import ClientAuthenticationError, HttpResponseError
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient
from flask import Flask

app = Flask(__name__)


def describe(name):
    value = os.environ.get(name, "")
    if not value:
        return f"{name} is not configured."
    if value.startswith("@Microsoft.KeyVault("):
        return f"{name} is set, but it is still the reference text: App Service did not resolve it."
    return f"{name} is configured, ending in ...{value[-4:]}."


@app.get("/")
def home():
    lines = [describe("AI_API_KEY")]
    if "AI_API_KEY_PINNED" in os.environ:
        lines.append(describe("AI_API_KEY_PINNED"))
    if "MODEL_VERSION" in os.environ:
        lines.append(f"MODEL_VERSION = {os.environ['MODEL_VERSION']}")
    return "".join(f"<p>{line}</p>" for line in lines)


@app.get("/secret")
def secret():
    vault, name = os.environ.get("KEY_VAULT_NAME"), os.environ.get("SECRET_NAME")
    if not vault or not name:
        return "<p>KEY_VAULT_NAME and SECRET_NAME are not set.</p>"
    try:
        # Same line as 01-read-secret.py: on App Service, DefaultAzureCredential finds the web app's managed identity.
        client = SecretClient(vault_url=f"https://{vault}.vault.azure.net", credential=DefaultAzureCredential())
        # No version argument: always the latest. This page reads the vault on every request; a real app keeps
        # the value for a short time and reads again.
        value = client.get_secret(name)
    except ClientAuthenticationError:
        return "<p>The app could not sign in: no identity gave it a token.</p>"
    except HttpResponseError as error:
        return f"<p>Key Vault answered {error.status_code} {error.reason}.</p>"
    return f"<p>Read by SDK: version {value.properties.version}, ending in ...{value.value[-4:]}.</p>"
