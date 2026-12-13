"""Read a secret through a Key Vault reference stored in App Configuration.

The store holds only the secret's address. The provider reads the secret from the vault with the credential you give
it as keyvault_credential, so this identity needs a role on the store and a role on the vault.
Shows that the secret arrived (its length and last four characters), never the whole value.
Needs: AZURE_APPCONFIG_ENDPOINT in .env, App Configuration Data Reader on the store, Key Vault Secrets User (or
Officer) on the vault, and `az login`.
Run: python 03-keyvault-reference.py
"""
import os

from azure.appconfiguration.provider import SettingSelector, load
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
credential = DefaultAzureCredential()

config = load(
    endpoint=os.environ["AZURE_APPCONFIG_ENDPOINT"],
    credential=credential,          # signs in to App Configuration
    keyvault_credential=credential,  # signs in to every key vault a reference points at
    selects=[SettingSelector(key_filter="Secrets:*")],
    trim_prefixes=["Secrets:"],
)

secret = config["AIApiKey"]
print("Secrets:AIApiKey is a Key Vault reference: the store holds its address, the vault holds the secret.")
print(f"AIApiKey arrived: {len(secret)} characters, ending in ...{secret[-4:]}")
