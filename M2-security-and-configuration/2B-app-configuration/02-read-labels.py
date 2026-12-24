"""Read the settings of one environment: the unlabeled settings, with the environment's label on top.

Then read the same store with the plain client: the label names, one exact setting, and a list of settings.
Settings whose content type is application/json come back as Python objects (a dict or a list), not as text.
Needs: AZURE_APPCONFIG_ENDPOINT and APP_ENV in .env, the App Configuration Data Reader role on the store, and `az login`.
Run: python 02-read-labels.py (APP_ENV=Development python 02-read-labels.py reads the other environment)
"""
import os

from azure.appconfiguration import AzureAppConfigurationClient
from azure.appconfiguration.provider import SettingSelector, load
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
endpoint = os.environ["AZURE_APPCONFIG_ENDPOINT"]
environment = os.environ["APP_ENV"]  # the label to load: Development or Production
credential = DefaultAzureCredential()

# Selectors are applied in order and a later one wins when a key appears twice, so the environment's
# value replaces the unlabeled one, and a key with no value for this environment keeps the unlabeled value.
config = load(
    endpoint=endpoint,
    credential=credential,
    selects=[
        SettingSelector(key_filter="Assistant:*"),
        SettingSelector(key_filter="Assistant:*", label_filter=environment),
    ],
    trim_prefixes=["Assistant:"],
)

print(f"Environment: {environment}")
for key, value in sorted(config.items()):
    print(f"{key} = {value}")

# Backend and Regions have the content type application/json, so the provider parsed them.
print(f"Backend endpoint: {config['Backend']['endpoint']}; first region: {config['Regions'][0]}")

# The plain client. get_configuration_setting returns one setting; the list_ calls return collections.
# It gives the value as stored: the JSON text of Backend, where the provider gave a dict.
client = AzureAppConfigurationClient(base_url=endpoint, credential=credential)
print("Labels in the store:", sorted(label.name for label in client.list_labels() if label.name))
one = client.get_configuration_setting(key="Assistant:Backend", label=environment)
print(f"get_configuration_setting for {environment}: {one.key} = {one.value}")
keys = sorted(s.key for s in client.list_configuration_settings(key_filter="Assistant:*", label_filter=environment))
print(f"list_configuration_settings for {environment}: {keys}")
