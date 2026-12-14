"""Read settings from Azure App Configuration: many into a dictionary, and one with the plain client.

Shows the settings that have no label: the code holds only the store's address, and you sign in with Microsoft Entra.
The provider (load) reads every setting that matches a selector. The client (AzureAppConfigurationClient) reads one
exact setting by key and label.
Needs: AZURE_APPCONFIG_ENDPOINT in .env, the App Configuration Data Reader role (or Data Owner) on the store, and `az login`.
Run: python 01-read-settings.py
"""
import os

from azure.appconfiguration import AzureAppConfigurationClient
from azure.appconfiguration.provider import SettingSelector, load
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
endpoint = os.environ["AZURE_APPCONFIG_ENDPOINT"]

# One credential for both. DefaultAzureCredential works on your machine (your `az login`) and on Azure (the app's
# managed identity) with no code change. ManagedIdentityCredential would allow only the managed identity, and
# ClientSecretCredential would need a client secret stored somewhere.
credential = DefaultAzureCredential()

# Only the keys that start with "Assistant:", and only those with no label (the default).
# trim_prefixes removes the prefix, so "Assistant:MaxResults" is read as "MaxResults".
config = load(
    endpoint=endpoint,
    credential=credential,
    selects=[SettingSelector(key_filter="Assistant:*")],
    trim_prefixes=["Assistant:"],
)

print(f"Loaded {len(config)} settings from {endpoint}")
for key, value in config.items():
    print(f"{key} = {value}")

# The plain client reads one exact setting. No label means the unlabeled value.
client = AzureAppConfigurationClient(base_url=endpoint, credential=credential)
one = client.get_configuration_setting(key="Assistant:MaxResults")
print(f"get_configuration_setting: {one.key} = {one.value}")
