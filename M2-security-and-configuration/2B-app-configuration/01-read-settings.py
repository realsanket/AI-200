"""Read settings from Azure App Configuration into a dictionary.

Shows the settings that have no label: the code holds only the store's address, and you sign in with Microsoft Entra.
Needs: AZURE_APPCONFIG_ENDPOINT in .env, the App Configuration Data Reader role (or Data Owner) on the store, and `az login`.
Run: python 01-read-settings.py
"""
import os

from azure.appconfiguration.provider import SettingSelector, load
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
endpoint = os.environ["AZURE_APPCONFIG_ENDPOINT"]

# Only the keys that start with "Assistant:", and only those with no label (the default).
# trim_prefixes removes the prefix, so "Assistant:MaxResults" is read as "MaxResults".
config = load(
    endpoint=endpoint,
    credential=DefaultAzureCredential(),
    selects=[SettingSelector(key_filter="Assistant:*")],
    trim_prefixes=["Assistant:"],
)

print(f"Loaded {len(config)} settings from {endpoint}")
for key, value in config.items():
    print(f"{key} = {value}")
