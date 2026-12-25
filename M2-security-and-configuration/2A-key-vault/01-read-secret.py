"""Read a secret from Azure Key Vault without any key in the code.

Shows that the secret arrived (its name, version, length and last four characters, never the whole value) and what
Key Vault answers when the identity has no role.
Needs: KEY_VAULT_NAME and SECRET_NAME in .env, a role that reads secrets on the vault, and `az login`.
Run: python 01-read-secret.py
"""
import os

from azure.core.exceptions import HttpResponseError
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient
from dotenv import load_dotenv

load_dotenv()
vault_url = f"https://{os.environ['KEY_VAULT_NAME']}.vault.azure.net"
secret_name = os.environ["SECRET_NAME"]

# The code holds a name and a credential object, never a key. Locally the credential is your `az login`;
# on Azure the same line finds the app's managed identity.
client = SecretClient(vault_url=vault_url, credential=DefaultAzureCredential())

try:
    secret = client.get_secret(secret_name)
except HttpResponseError as error:
    print(f"Key Vault answered {error.status_code} {error.reason}.")
    if error.status_code == 403:
        print("The vault refused the request. Most often this identity has no role that reads secrets on the vault.")
        print("A vault that limits which networks may reach it can answer 403 too. The vault's own message:")
        print(error.message)
    raise SystemExit(1)

print(f"Vault:   {vault_url}")
print(f"Secret:  {secret.name} (version {secret.properties.version})")
print(f"Arrived: {len(secret.value)} characters, ending in ...{secret.value[-4:]}")
