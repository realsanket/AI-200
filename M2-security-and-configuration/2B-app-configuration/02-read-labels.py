"""Read the settings of one environment: the unlabeled settings, with the environment's label on top.

Needs: AZURE_APPCONFIG_ENDPOINT and APP_ENV in .env, the App Configuration Data Reader role on the store, and `az login`.
Run: python 02-read-labels.py (APP_ENV=Development python 02-read-labels.py reads the other environment)
"""
import os

from azure.appconfiguration.provider import SettingSelector, load
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
environment = os.environ["APP_ENV"]  # the label to load: Development or Production

# Selectors are applied in order and a later one wins when a key appears twice, so the environment's
# value replaces the unlabeled one, and a key with no value for this environment keeps the unlabeled value.
config = load(
    endpoint=os.environ["AZURE_APPCONFIG_ENDPOINT"],
    credential=DefaultAzureCredential(),
    selects=[
        SettingSelector(key_filter="Assistant:*"),
        SettingSelector(key_filter="Assistant:*", label_filter=environment),
    ],
    trim_prefixes=["Assistant:"],
)

print(f"Environment: {environment}")
for key, value in config.items():
    print(f"{key} = {value}")
