"""A tiny web app whose answer is switched by the AIEnabled feature flag, with no restart and no new deployment.

GET /assistant refreshes the configuration, then asks the feature management library whether AIEnabled is on.
Flip the flag in App Configuration and a request after the refresh interval shows the new answer.
Needs: AZURE_APPCONFIG_ENDPOINT and APP_ENV in .env, the App Configuration Data Reader role on the store, and `az login`.
Run: python 04-feature-flag.py, then open http://localhost:8000/assistant
"""
import os

from azure.appconfiguration.provider import SettingSelector, load
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from featuremanagement import FeatureManager
from flask import Flask

load_dotenv()
environment = os.environ["APP_ENV"]

config = load(
    endpoint=os.environ["AZURE_APPCONFIG_ENDPOINT"],
    credential=DefaultAzureCredential(),
    selects=[
        SettingSelector(key_filter="Assistant:*"),
        SettingSelector(key_filter="Assistant:*", label_filter=environment),
    ],
    trim_prefixes=["Assistant:"],
    feature_flag_enabled=True,  # load the feature flags too
    feature_flag_refresh_enabled=True,  # and look for changes to them when refresh() is called
    refresh_interval=10,  # seconds between checks of the store (the default is 30)
)
features = FeatureManager(config)

app = Flask(__name__)


@app.get("/assistant")
def assistant():
    config.refresh()  # returns at once until refresh_interval has passed, then asks the store
    if features.is_enabled("AIEnabled"):
        answer = "AI assistant is available."
    else:
        answer = "AI assistant is not available."
    body = f"{answer}\nEnvironment: {environment} · MaxResults: {config['MaxResults']}\n"
    return body, {"Content-Type": "text/plain; charset=utf-8"}


if __name__ == "__main__":
    app.run(port=8000)
