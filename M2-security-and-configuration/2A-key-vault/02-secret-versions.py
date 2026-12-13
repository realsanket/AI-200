"""List every version of a secret, and show which one get_secret() returns.

Key Vault never overwrites a secret: setting the same name again adds a version. Listing versions shows their ids and
dates, never their values.
Needs: KEY_VAULT_NAME and SECRET_NAME in .env, a role that reads secrets on the vault, and `az login`.
Run: python 02-secret-versions.py
"""
import os

from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient
from dotenv import load_dotenv

load_dotenv()
secret_name = os.environ["SECRET_NAME"]
client = SecretClient(
    vault_url=f"https://{os.environ['KEY_VAULT_NAME']}.vault.azure.net",
    credential=DefaultAzureCredential(),
)

versions = sorted(
    client.list_properties_of_secret_versions(secret_name), key=lambda v: v.created_on, reverse=True
)
print(f"{secret_name} has {len(versions)} version(s), newest first:")
for v in versions:
    print(f"  {v.version}  created {v.created_on:%Y-%m-%d %H:%M:%S}  enabled={v.enabled}")

latest = client.get_secret(secret_name)
print(f"get_secret('{secret_name}') without a version returned: {latest.properties.version}")
