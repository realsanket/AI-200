"""SketchCart's web app. It reads the settings of its shopping assistant from Azure App Configuration as itself, with its managed identity and no key.

/settings   the settings of its environment (the unlabeled ones with the APP_ENV label on top), and the secret that a
            Key Vault reference in the store points at: its length and last four characters, never the value.
/assistant  whether the AIEnabled feature flag is on, after refreshing the configuration. Name the caller in the
            query, as 04-feature-flag.py does: /assistant?user=sam&group=Pilot

App settings it reads: AZURE_APPCONFIG_ENDPOINT, APP_ENV, and MANAGED_IDENTITY_ONLY (set it to 1 to allow only the app's
managed identity). The web app's identity needs App Configuration Data Reader on the store and Key Vault Secrets User
on the vault.
"""
import os

from azure.appconfiguration.provider import SettingSelector, WatchKey, load
from azure.core.exceptions import AzureError
from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
from featuremanagement import FeatureManager, TargetingContext
from flask import Flask, request

app = Flask(__name__)

# DefaultAzureCredential works on Azure and on a laptop. ManagedIdentityCredential tries nothing but the app's own identity.
credential = ManagedIdentityCredential() if os.environ.get("MANAGED_IDENTITY_ONLY") == "1" else DefaultAzureCredential()

config = None
features = None


def targeting_accessor():
    """Who is asking: the user and the groups named in the query."""
    return TargetingContext(user_id=request.args.get("user", ""), groups=request.args.getlist("group"))


def on_refresh_error(error):
    """A check of the store failed (no network, or too many requests). The app goes on with the values it has in memory."""
    app.logger.warning("Could not check App Configuration (%s). Keeping the values in memory.", type(error).__name__)


def current():
    """Load the configuration on the first request that finds the endpoint set; after that, refresh it."""
    global config, features
    if config is None:
        endpoint = os.environ.get("AZURE_APPCONFIG_ENDPOINT")
        if not endpoint:
            return None
        environment = os.environ.get("APP_ENV", "Production")
        config = load(
            endpoint=endpoint,
            credential=credential,
            keyvault_credential=credential,  # signs in to the key vault that the reference points at
            selects=[
                SettingSelector(key_filter="Assistant:*"),
                SettingSelector(key_filter="Assistant:*", label_filter=environment),
                SettingSelector(key_filter="Secrets:*"),
            ],
            trim_prefixes=["Assistant:", "Secrets:"],
            refresh_on=[WatchKey("Assistant:Sentinel")],
            feature_flag_enabled=True,
            feature_flag_refresh_enabled=True,
            refresh_interval=10,
            on_refresh_error=on_refresh_error,  # without it, a failed check raises instead
            startup_timeout=10,  # seconds: give up quickly (the default is 100) and try again on the next request
        )
        features = FeatureManager(config, targeting_context_accessor=targeting_accessor)
    config.refresh()
    return config


def text(body):
    return body + "\n", {"Content-Type": "text/plain; charset=utf-8"}


def not_ready(error):
    return text(
        f"Could not read App Configuration ({type(error).__name__}). The identity needs App Configuration Data Reader "
        "on the store and Key Vault Secrets User on the vault; a new role assignment takes a few minutes to apply."
    )


@app.get("/settings")
def settings():
    try:
        loaded = current()
    except (AzureError, TimeoutError) as error:
        return not_ready(error)
    if loaded is None:
        return text("AZURE_APPCONFIG_ENDPOINT is not set.")
    secret = loaded.get("AIApiKey", "")
    return text(
        f"Credential: {type(credential).__name__}\n"
        f"MaxResults = {loaded.get('MaxResults', 'not set')}\n"
        f"Backend endpoint = {loaded.get('Backend', {}).get('endpoint', 'not set')}\n"
        f"AIApiKey arrived: {len(secret)} characters, ending in ...{secret[-4:]}"
    )


@app.get("/assistant")
def assistant():
    try:
        loaded = current()
    except (AzureError, TimeoutError) as error:
        return not_ready(error)
    if loaded is None:
        return text("AZURE_APPCONFIG_ENDPOINT is not set.")
    answer = "AI assistant is available." if features.is_enabled("AIEnabled") else "AI assistant is not available."
    return text(f"{answer}\nMaxResults: {loaded.get('MaxResults', 'not set')}")


if __name__ == "__main__":
    app.run(port=8000)
