# 2A · Azure Key Vault

An application needs secrets: here, the API key of an AI service. This section keeps that key out of the code and out of the app's
settings: it lives in Azure Key Vault, and the application reads it with its own identity. The key in this section is an obviously
fake one (`fake-ai-api-key-0001`), so nothing here needs a real AI deployment.

## Starting state

This section starts from a web app that already runs. `setup.sh` makes it, because App Service is taught in its own section:

- a resource group (`rg-demo-ai200-m2-keyvault`),
- an App Service plan and a Linux web app that runs [`webapp/`](webapp/), a Flask page that only says whether its `AI_API_KEY`
  setting is configured (at the start it says it is not).

`setup.sh` does not make the key vault: that is the first lab. It needs the Azure CLI signed in (`az login`) and the `zip` command;
the scripts need Python 3.13.

```bash
./setup.sh
```

It prints what it made and writes `RESOURCE_GROUP`, `LOCATION` and `WEB_APP_NAME` into `.env`. Load them into your shell, and set up
Python for the scripts:

```bash
set -a; source .env; set +a
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Lectures

| Lecture | Files |
|---|---|
| Why application secrets belong in Azure Key Vault | no files: a concept |
| Create a key vault and store a secret | no files: the commands are in the README section below |
| Retrieve a Key Vault secret using Python and managed identity | [`01-read-secret.py`](01-read-secret.py) |
| Use Key Vault references in Azure App Service | [`webapp/`](webapp/) and the README section below |
| Secret versions, rotation and application refresh | [`02-secret-versions.py`](02-secret-versions.py) and the README section below |

### Create a key vault and store a secret

Make the vault with Azure role-based access control, then give yourself the role that manages secrets. Making the vault does not
let you read or write its secrets: that needs a role on the vault.

```bash
KEY_VAULT_NAME="kv-ai200-$RANDOM$RANDOM"   # unique across Azure, 3 to 24 characters
SECRET_NAME="ai-api-key"

az keyvault create --name "$KEY_VAULT_NAME" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" \
  --enable-rbac-authorization true

VAULT_ID=$(az keyvault show --name "$KEY_VAULT_NAME" --query id --output tsv)
az role assignment create --role "Key Vault Secrets Officer" \
  --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --scope "$VAULT_ID"
```

A new role assignment takes a few minutes to apply. Then store the fake key as a secret; the command prints the secret's address,
not its value:

```bash
az keyvault secret set --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --value "fake-ai-api-key-0001" \
  --query id --output tsv
```

```
https://<vault-name>.vault.azure.net/secrets/ai-api-key/<version>
```

If it answers `Forbidden`, the role has not applied yet: wait a minute and run it again. Keep the names for the scripts:

```bash
printf 'KEY_VAULT_NAME=%s\nSECRET_NAME=%s\n' "$KEY_VAULT_NAME" "$SECRET_NAME" >> .env
```

The Key Vault quickstart also passes `--enable-purge-protection true`. This vault leaves it off: it cannot be switched off again,
and while it is on, a deleted vault cannot be purged until its retention period ends. Turn it on for a vault you keep.

### Retrieve a Key Vault secret using Python and managed identity

```bash
python 01-read-secret.py
```

```
Vault:   https://<vault-name>.vault.azure.net
Secret:  ai-api-key (version <version>)
Arrived: 20 characters, ending in ...0001
```

The script prints the length and the last four characters, never the whole value. Its credential is `DefaultAzureCredential`, and the
same line of code works in two places:

| Where it runs | Which identity it uses | Which role it needs |
|---|---|---|
| Your machine | your `az login` account | the **Key Vault Secrets Officer** role from the lab above (it can read secrets too) |
| An app deployed on Azure (App Service, Container Apps, a VM) | the app's managed identity | **Key Vault Secrets User**: it only reads secret values |

A managed identity has no password to store or rotate: Azure manages it. To give one the read role, use its principal id (the
Key Vault references lab below does this for the web app in one command):

```bash
az role assignment create --role "Key Vault Secrets User" \
  --assignee-object-id <principal-id-of-the-managed-identity> \
  --assignee-principal-type ServicePrincipal --scope "$VAULT_ID"
```

A role granted to one identity does not help another. Run the script as an account with no role on the vault and it prints
`Key Vault answered 403 Forbidden`: the sign-in worked (the token is real), but the identity is not authorized.

### Use Key Vault references in Azure App Service

A Key Vault reference is an app setting whose value points at a secret. App Service reads the secret with the web app's identity and
puts its value where the setting is, so the code reads `os.environ["AI_API_KEY"]` and knows nothing about Key Vault. Look at the
page first; it is not configured yet:

```bash
HOST=$(az webapp show --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" --query defaultHostName --output tsv)
curl "https://$HOST"
```

```
<p>AI_API_KEY is not configured.</p>
```

Turn on the web app's system-assigned identity and give it the read role on the vault, in one command:

```bash
az webapp identity assign --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --scope "$VAULT_ID" --role "Key Vault Secrets User"
```

Write the reference as the setting's value. A reference without a version always follows the latest version of the secret:

```bash
SECRET_URI="https://$KEY_VAULT_NAME.vault.azure.net/secrets/$SECRET_NAME"
az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --settings AI_API_KEY="@Microsoft.KeyVault(SecretUri=$SECRET_URI)"
```

The output lists the app's settings: `AI_API_KEY` holds the reference text, not the secret. The change restarts the app. To see
that it resolved:

- Call the page again: it should say `AI_API_KEY is configured.` (a role assignment can take a few minutes, so wait and retry).
- In the portal, open the web app, then **Settings** > **Environment variables** > **App settings** and edit `AI_API_KEY`: the dialog
  shows the resolution status, including any error.
- Or use **Diagnose and solve problems** > **Availability and Performance** > **Web app down**, and search for
  **Key Vault Application Settings Diagnostics**.

If a reference cannot be resolved (the identity has no role, the secret does not exist, or the syntax is wrong), App Service does not
fail: it gives the app the reference text itself. The page then says `AI_API_KEY is set, but it is still the reference text`.

### Secret versions, rotation and application refresh

Setting a secret again does not overwrite it: the vault adds a new version under the same name. Add one, then list them:

```bash
az keyvault secret set --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --value "fake-ai-api-key-0002" \
  --query id --output tsv
az keyvault secret list-versions --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --query "[].id" --output tsv
python 02-secret-versions.py
```

```
ai-api-key has 2 version(s), newest first:
  <version-2>  created <date and time>  enabled=True
  <version-1>  created <date and time>  enabled=True
get_secret('ai-api-key') without a version returned: <version-2>
```

Asking for a secret by name alone returns the latest version, and listing versions never shows their values. Old versions stay in
the vault; you can turn one off, but not delete it.

How soon does an application use the new version? That depends on how it reads the secret:

- **Code that calls Key Vault** (`01-read-secret.py`) gets the latest version on every `get_secret` call. If the app keeps the value
  in memory (as it should, to avoid calling the vault on every request), it sees the new version when it reads again.
- **An App Service Key Vault reference without a version**: the Learn page "Use Key Vault references as app settings" says the app
  "begins using the latest version within 24 hours", because App Service caches the value and refetches it every 24 hours. Any
  configuration change to the app restarts it and refetches every referenced secret at once. You can also force it with an
  authenticated POST request to the refresh endpoint that page names:

  ```bash
  APP_ID=$(az webapp show --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" --query id --output tsv)
  az rest --method post \
    --url "https://management.azure.com$APP_ID/config/configreferences/appsettings/refresh?api-version=2022-03-01"
  ```

- **A reference that names a version** (`SecretVersion=…`, or the version at the end of the `SecretUri`) keeps using that version.

Key Vault stores versions and sends notifications; it does not change the credential at the service that issued it. Making the new
key at that service, storing it as a new version, and letting applications notice are three separate jobs.

## Clean up

```bash
az group delete --name rg-demo-ai200-m2-keyvault --yes --no-wait
```

The App Service plan costs money for every hour it exists, even when nothing uses it, so delete the group when you finish. A deleted
key vault is kept in a soft-deleted state and holds its name for the retention period (90 days unless you chose another); the names
here are random, so this does not get in the way. To remove it for good, once the group is gone:

```bash
az keyvault purge --name "$KEY_VAULT_NAME"
```
