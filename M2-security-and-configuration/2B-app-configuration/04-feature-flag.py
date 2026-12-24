"""A tiny web app whose answer is switched by App Configuration, with no restart and no new deployment.

GET /assistant refreshes the configuration, then asks the feature management library two things:
  - is the AIEnabled flag on for this caller (a flag with a targeting filter answers differently per user and group), and
  - which variant of the AssistantLayout flag does this caller get.
The caller is named in the query: /assistant?user=sam&group=Pilot
Change a flag and a request after the refresh interval shows the new answer. Change a setting, then the Sentinel key
last, and the next check after the interval reloads every setting together.
Needs: AZURE_APPCONFIG_ENDPOINT and APP_ENV in .env, the App Configuration Data Reader role on the store, and `az login`.
Run: python 04-feature-flag.py, then open http://localhost:8000/assistant
"""
import logging
import os

from azure.appconfiguration.provider import SettingSelector, WatchKey, load
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from featuremanagement import FeatureManager, TargetingContext
from flask import Flask, request

load_dotenv()
environment = os.environ["APP_ENV"]


def on_refresh_error(error):
    """A check of the store failed (no network, or too many requests). The app goes on with the values it has in memory."""
    logging.warning("Could not check App Configuration (%s). Keeping the values in memory.", type(error).__name__)


config = load(
    endpoint=os.environ["AZURE_APPCONFIG_ENDPOINT"],
    credential=DefaultAzureCredential(),
    selects=[
        SettingSelector(key_filter="Assistant:*"),
        SettingSelector(key_filter="Assistant:*", label_filter=environment),
    ],
    trim_prefixes=["Assistant:"],
    refresh_on=[WatchKey("Assistant:Sentinel")],  # all settings reload together when this key changes
    feature_flag_enabled=True,  # load the feature flags too
    feature_flag_refresh_enabled=True,  # and look for changes to them when refresh() is called
    refresh_interval=10,  # seconds between checks of the store (the default is 30)
    on_refresh_error=on_refresh_error,  # without it, a failed check raises and the page answers with a server error
)


def targeting_accessor():
    """Who is asking: the user and the groups named in the query. Targeting filters and variants use this."""
    return TargetingContext(user_id=request.args.get("user", ""), groups=request.args.getlist("group"))


features = FeatureManager(config, targeting_context_accessor=targeting_accessor)

app = Flask(__name__)


@app.get("/assistant")
def assistant():
    config.refresh()  # returns at once until refresh_interval has passed, then asks the store
    if features.is_enabled("AIEnabled"):
        answer = "AI assistant is available."
    else:
        answer = "AI assistant is not available."
    layout = features.get_variant("AssistantLayout")  # None when the flag does not exist (yet)
    body = (
        f"{answer}\n"
        f"Layout: {layout.name if layout else 'none'}\n"
        f"Environment: {environment} · MaxResults: {config['MaxResults']}\n"
    )
    return body, {"Content-Type": "text/plain; charset=utf-8"}


if __name__ == "__main__":
    app.run(port=8000)
