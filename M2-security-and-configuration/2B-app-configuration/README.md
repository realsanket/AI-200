# 2B · Azure App Configuration

An AI application's behavior (how many results it uses, which style it answers in, whether the AI feature is on at all) should
change without rebuilding or redeploying it. This section moves those choices out of the code and into Azure App Configuration:
settings, labels for each environment, a Key Vault reference for the one secret, and a feature flag, `AIEnabled`, that switches
a running application.

The code, the configuration and the secrets stay three separate things: code lives in the app, ordinary settings and flags live in
App Configuration, and secrets stay in Key Vault, which App Configuration only points to.

## Starting state

This section starts from a small key vault that already holds one secret. `setup.sh` makes it, because the Key Vault reference
lecture needs something to point at and Key Vault is taught in its own section:

- a resource group (`rg-demo-ai200-m2-appconfig`),
- a key vault with Azure role-based access control, holding one secret, `ai-api-key`, whose value is the fake key
  `fake-ai-api-key-0001`. `setup.sh` gives your account the **Key Vault Secrets Officer** role on it to store the secret; that
  role can read the secret too.

`setup.sh` does not make the App Configuration store: that is the first lab. It needs the Azure CLI signed in (`az login`); the
scripts need Python 3.13.

```bash
./setup.sh
```

It prints what it made and writes `RESOURCE_GROUP`, `LOCATION`, `KEY_VAULT_NAME` and `SECRET_URI` into `.env`. Load them into
your shell, and set up Python:

```bash
set -a; source .env; set +a
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Lectures

| Lecture | Files |
|---|---|
| Azure App Configuration: settings, labels and feature flags | no files: a concept |
| Create an App Configuration store and read settings from Python | [`01-read-settings.py`](01-read-settings.py) and the README section below |
| Environment-specific labels and Key Vault references | [`02-read-labels.py`](02-read-labels.py), [`03-keyvault-reference.py`](03-keyvault-reference.py) and the README section below |
| Change a feature flag in a running application | [`04-feature-flag.py`](04-feature-flag.py) and the README section below |

### Create an App Configuration store and read settings from Python

Create the store. The Azure CLI creates a **Standard** store, which bills per day, unless you say otherwise: the labs use the **Free**
tier.

```bash
APPCONFIG_NAME="appcs-ai200-$RANDOM$RANDOM"   # unique across Azure: 5 to 50 characters; letters, digits and hyphens
az appconfig create --name "$APPCONFIG_NAME" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" --sku Free
```

A Free store allows 1,000 requests a day (after that every request fails with HTTP 429 until midnight UTC) and three Free stores per
region per subscription.

Creating the store does not let you read or write its settings with Microsoft Entra: that needs a data role on the store. Give
yourself **App Configuration Data Owner** (read and write). An application that only reads needs **App Configuration Data Reader**.
A new role assignment can take up to 15 minutes to apply.

```bash
STORE_ID=$(az appconfig show --name "$APPCONFIG_NAME" --resource-group "$RESOURCE_GROUP" --query id --output tsv)
az role assignment create --role "App Configuration Data Owner" \
  --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --scope "$STORE_ID"
```

Add two settings. The CLI signs in with an access key unless you say `--auth-mode login`; this uses your sign-in, like the Python
code does. The keys share the prefix `Assistant:`, so a script can ask for just them (the Key Vault reference you add later is not
one of them):

```bash
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:MaxResults" --value 3
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:ResponseStyle" --value concise
az appconfig kv list --name "$APPCONFIG_NAME" --auth-mode login --key "Assistant:*" --fields key label value --output table
```

Keep the store's name and address for the scripts:

```bash
echo "APPCONFIG_NAME=$APPCONFIG_NAME" >> .env
echo "AZURE_APPCONFIG_ENDPOINT=$(az appconfig show --name "$APPCONFIG_NAME" --resource-group "$RESOURCE_GROUP" --query endpoint --output tsv)" >> .env
echo "APP_ENV=Production" >> .env
```

Read the settings from Python:

```bash
python 01-read-settings.py
```

```
Loaded 2 settings from https://<store-name>.azconfig.io
MaxResults = 3
ResponseStyle = concise
```

The provider loads into a dictionary the settings that match the selector and have no label (the default). The code holds the
store's address and no secret; `DefaultAzureCredential` signs you in with `az login`, and a deployed app would use its managed
identity.

### Environment-specific labels and Key Vault references

A label gives one key a different value per environment. Add a `Production` value for `MaxResults` and a `Development` value for
`ResponseStyle`, and look at the store: the settings you added before have no label.

```bash
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:MaxResults" --value 5 --label Production
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:ResponseStyle" --value detailed --label Development
az appconfig kv list --name "$APPCONFIG_NAME" --auth-mode login --key "Assistant:*" --fields key label value --output table
```

`02-read-labels.py` loads the unlabeled settings first, then the ones with the environment's label; a later selector wins when a key
appears twice. `APP_ENV` picks the label:

```bash
APP_ENV=Production python 02-read-labels.py
APP_ENV=Development python 02-read-labels.py
```

```
Environment: Production
MaxResults = 5
ResponseStyle = concise
```

```
Environment: Development
MaxResults = 3
ResponseStyle = detailed
```

Each environment overrides only what differs: `Production` has no `ResponseStyle` of its own, so it keeps the unlabeled `concise`.
Labels are a convention of your code, not security: someone who must not read the Production values needs a separate store.

Now the secret. Add a **Key Vault reference**: a key whose value is the secret's address in Key Vault, not the secret. The address in
`SECRET_URI` has no version, so the reference always means the latest version of the secret.

```bash
az appconfig kv set-keyvault --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Secrets:AIApiKey" --secret-identifier "$SECRET_URI"
az appconfig kv list --name "$APPCONFIG_NAME" --auth-mode login --key "Secrets:*" --fields key value
```

The listing shows the secret's address, not its value. Then read it from Python:

```bash
python 03-keyvault-reference.py
```

```
Secrets:AIApiKey is a Key Vault reference: the store holds its address, the vault holds the secret.
AIApiKey arrived: 20 characters, ending in ...0001
```

App Configuration never reads the vault: the application does, and it must sign in to both. `keyvault_credential` is the credential
the provider uses for the key vault, and resolving Key Vault references from Python needs Microsoft Entra, not a connection
string. So the identity running the code needs two roles: one on the store and one on the vault. Locally that is you (Data Owner
on the store, Secrets Officer on the vault). For a deployed application's managed identity, give it the two read roles:

```bash
VAULT_ID=$(az keyvault show --name "$KEY_VAULT_NAME" --query id --output tsv)
az role assignment create --role "App Configuration Data Reader" \
  --assignee-object-id <principal-id-of-the-managed-identity> --assignee-principal-type ServicePrincipal --scope "$STORE_ID"
az role assignment create --role "Key Vault Secrets User" \
  --assignee-object-id <principal-id-of-the-managed-identity> --assignee-principal-type ServicePrincipal --scope "$VAULT_ID"
```

If the secret is rotated in Key Vault, the provider has to read it again: its `secret_refresh_interval` option (seconds, at least
1) refreshes resolved secrets on a timer.

### Change a feature flag in a running application

Create the flag. A flag made with `az appconfig feature set` starts turned off:

```bash
az appconfig feature set --name "$APPCONFIG_NAME" --auth-mode login --yes --feature AIEnabled
```

Start the application. It is a small Flask app with one route, `/assistant`:

```bash
python 04-feature-flag.py
```

In another terminal (run `set -a; source .env; set +a` there too, for the `az` commands below), call it:

```bash
curl http://localhost:8000/assistant
```

```
AI assistant is not available.
Environment: Production · MaxResults: 5
```

Turn the flag on, wait ten seconds and call the same running application again. Nothing is restarted or redeployed:

```bash
az appconfig feature enable --name "$APPCONFIG_NAME" --auth-mode login --yes --feature AIEnabled
sleep 10
curl http://localhost:8000/assistant
```

```
AI assistant is available.
Environment: Production · MaxResults: 5
```

`az appconfig feature disable` turns it off again; you can also flip it in the portal, under **Feature manager**. What happens:

- App Configuration does not push anything. On each request the app calls `config.refresh()`, which returns at once until
  `refresh_interval` has passed (10 seconds in this file; the default is 30) and only then asks the store whether a flag changed.
  A running app that gets no requests never checks.
- `feature_flag_enabled=True` loads the flags; `feature_flag_refresh_enabled=True` makes `refresh()` watch them. Flags do not need
  a sentinel key.
- `FeatureManager.is_enabled("AIEnabled")` answers from the flags the provider holds. A flag the store does not have counts as off.
- Settings refresh on their own track: `MaxResults` is read when the app starts and stays until a restart. To refresh settings
  too, pass `refresh_on=[WatchKey("Sentinel")]` and update the `Sentinel` key after you change the others (see "Use dynamic
  configuration in Python" on Microsoft Learn).
- A Free store counts every request toward its 1,000 a day, refresh checks included. Do not leave the app running against it.
- Deployed, the same code uses the app's managed identity, which needs the **App Configuration Data Reader** role on the store
  (the `az role assignment create` line is in the section above).

## Clean up

```bash
az group delete --name rg-demo-ai200-m2-appconfig --yes --no-wait
```

A Free App Configuration store costs nothing; a store created with the CLI's default (Standard) bills per day while it exists,
which is why the lab says `--sku Free`. A deleted key vault is kept in a soft-deleted state and holds its name for the retention
period (90 days unless you chose another); the names here are random, so this does not get in the way. To remove it for good, once
the group is gone:

```bash
az keyvault purge --name "$KEY_VAULT_NAME"
```
