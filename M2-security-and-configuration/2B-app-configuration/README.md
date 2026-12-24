# 2B · Azure App Configuration

SketchCart, our made-up online shop, has a shopping assistant in its web app. How many results it uses, which style it answers in
and whether it is on at all should change without rebuilding or redeploying the app. This section moves those choices out of the code and into Azure App Configuration:
settings, labels for each environment, a Key Vault reference for the one secret, and feature flags that switch a running
application, for everyone or for a group of users.

![What you build in this section: an App Configuration store with key-values, feature flags and a Key Vault reference, read by your scripts and by a web app with its managed identity](images/what-you-build.png)

The code, the configuration and the secrets stay three separate things: code lives in the app, ordinary settings and flags live in
App Configuration, and secrets stay in Key Vault, which App Configuration only points to.

## Starting state

This section starts from a small key vault that already holds one secret, and a small web app that already runs. `setup.sh` makes
them, because the lab about Key Vault references and managed identity needs a secret to point at and an app to run as, and Key Vault
and App Service are taught in their own sections:

- a resource group (`rg-demo-ai200-appconfig`),
- a key vault with Azure role-based access control, holding one secret, `ai-api-key`, whose value is the fake key
  `fake-ai-api-key-0001`. `setup.sh` gives your account the **Key Vault Secrets Officer** role on it to store the secret; that
  role can read the secret too,
- an App Service plan and a Linux web app that runs [`webapp/`](webapp/), a small Flask app with two pages, `/settings` and
  `/assistant`. They read App Configuration with the web app's own identity. At the start the app has no store to read, and says so.

`setup.sh` does not make the App Configuration store: that is the first lab. It needs the Azure CLI signed in (`az login`) and the
`zip` command; the scripts need Python 3.13.

```bash
./setup.sh
```

It prints what it made and writes `RESOURCE_GROUP`, `LOCATION`, `KEY_VAULT_NAME`, `SECRET_URI`, `VAULT_ID`, `WEB_APP_NAME` and `HOST` into `.env`. Load
them into your shell, and set up Python:

```bash
set -a; source .env; set +a
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If you run `setup.sh` again, it writes `.env` from the beginning, so the lines that you added for the store are lost. Add them
again, or use `./start-at.sh`.

**Starting later in the section?** `start-at.sh` makes everything the labs before yours make, with the same commands, and writes the
names into `.env`:

| Lab | What it starts from |
|---|---|
| Create an App Configuration store and read settings using Python | `./setup.sh` |
| Environment-specific settings with labels | the store with two settings, or `./start-at.sh labels` |
| Key Vault references and managed identity with App Configuration | the store with the settings of both environments, or `./start-at.sh keyvault` |
| Dynamic configuration refresh with a sentinel key | the store with the settings of both environments, or `./start-at.sh flags` |
| Feature flags: targeted rollout and variants | the flag `AIEnabled` on, the sentinel and eight results in `Production`, or `./start-at.sh rollout` |

After it, load `.env` and set up Python as above.

## Lectures

| Lecture | Files |
|---|---|
| Overview: Azure App Configuration | no files: a concept |
| Understanding settings, labels and feature flags | no files: the README section below |
| Create an App Configuration store and read settings using Python | [`01-read-settings.py`](01-read-settings.py) and the README section below |
| Environment-specific settings with labels | [`02-read-labels.py`](02-read-labels.py) and the README section below |
| Key Vault references and managed identity with App Configuration | [`03-keyvault-reference.py`](03-keyvault-reference.py), [`webapp/`](webapp/) and the README section below |
| Understanding dynamic refresh and sentinel keys | no files: the README section below |
| Dynamic configuration refresh with a sentinel key | [`04-feature-flag.py`](04-feature-flag.py) and the README section below |
| Feature flags: targeted rollout and variants | [`04-feature-flag.py`](04-feature-flag.py), [`webapp/`](webapp/) and the README section below |

### Understanding settings, labels and feature flags

An App Configuration store holds three kinds of object. Choose by what the value is:

| Object | What it holds | In this section |
|---|---|---|
| Key-value | a setting: text, a number, or JSON (give it the content type `application/json`); it can carry a label | `Assistant:MaxResults`; `Assistant:Regions`, a JSON list; `Assistant:Backend`, a JSON object for each environment |
| Key Vault reference | the address of a secret in Key Vault, not the secret | `Secrets:AIApiKey` |
| Feature flag | a switch, on or off; it can roll out to users, groups or a percentage of users, and it can hold variants | `AIEnabled`, switched and then rolled out to a group; `AssistantLayout`, with two variants |

So a token limit or a list of supported regions is a key-value, the API key is a Key Vault reference, a rollout to a percentage of
users or to a group is a feature flag, and a different layout for different groups of users, changed without touching code, is a
variant feature flag. Encrypting the store with your own key is not another kind of object: it is a setting of the store (the note
at the end of this section).

**One key, a different value for each environment: use labels.** A label is a second part of a setting's identity. The key stays the
same in your code (`Assistant:MaxResults`) and the app picks the label it runs as (`Development`, `Production`). The other choices
do not do that job:

- A **key prefix** organizes keys (`Assistant:`). The code asks for keys by name, so a prefix for each environment (`dev:`,
  `prod:`) changes the keys the code asks for.
- A **tag** describes a key-value, and a **resource tag** organizes Azure resources; neither selects a value.
- A **content type** says the format of the value, such as JSON.

A label is a convention of your code, not a security boundary: whoever can read the store can read every label.

**Who signs in.** A managed identity, for the store and for the vault. A connection string, an access key or a service principal
secret is a credential you would have to store, so it does not belong in the app. The identity needs a role on each service it
reads: **App Configuration Data Reader** on the store and **Key Vault Secrets User** on the vault. The store holds no secrets: for a
secret it holds a Key Vault reference, and the app reads the vault itself.

**The same questions for a Function app.** Where a setting or a secret lives for a Function app is the question 2A answers in its
first section, with the table of places. In short: a portal app setting is per app and stays out of Git (limit who can view and
change it); a Dockerfile `ENV` line is tied to the image, so one image cannot carry different secrets for each environment; and App
Configuration with Key Vault references, read through a managed identity, gives each environment its own settings and keeps the
secrets in the vault. The lab about Key Vault references and managed identity below does that last one.

> **Not run in the labs: encrypt the store with your own key.** By default App Configuration encrypts its data at rest with a key
> that Microsoft manages. With a customer-managed key it uses a key in your Key Vault instead. That is a setting of the store, so it
> does not change which object you create for a value. It needs a **Standard** (or Premium) store, where the labs use Free, and a
> key vault with purge protection, and a deleted vault with purge protection on cannot be purged until its retention period ends.
> That is why the labs do not run it. The steps, from the Microsoft Learn page "Use customer-managed keys to encrypt your
> configuration data" (you also need a role on the vault that lets you create keys, such as **Key Vault Crypto Officer**):
>
> ```bash
> az keyvault create --name <KeyVaultName> --resource-group <ResourceGroupName> --enable-purge-protection
> az keyvault key create --name <KeyName> --kty RSA --vault-name <KeyVaultName>
> az appconfig identity assign --name <StoreName> --resource-group <ResourceGroupName> --identities [system]
> az role assignment create --assignee <StorePrincipalId> --role "Key Vault Crypto Service Encryption User" --scope <KeyVaultResourceId>
> az appconfig update --name <StoreName> --resource-group <ResourceGroupName> --encryption-key-name <KeyName> --encryption-key-vault <KeyVaultUri>
> ```

### Create an App Configuration store and read settings using Python

In the portal: **App Configuration** > **Create**, with this section's resource group, a name of your own and the **Free** pricing tier.
Then, on the store, **Access control (IAM)** > **Add role assignment**, **App Configuration Data Owner**, your own account; and
**Configuration explorer** > **Create** > **Key-value** for the two settings below.

If you used the portal, add these lines at the end of `.env` (the endpoint is on the store's **Overview** page), run
`set -a; source .env; set +a`, and skip the commands below that create:

```
APPCONFIG_NAME=<your store's name>
AZURE_APPCONFIG_ENDPOINT=https://<your store's name>.azconfig.io
APP_ENV=Production
```

`STORE_ID` is needed only for the role commands of the later labs:
`STORE_ID=$(az appconfig show --name "$APPCONFIG_NAME" --resource-group "$RESOURCE_GROUP" --query id --output tsv)`.

With commands: create the store. The Azure CLI creates a **Standard** store, which bills per day, unless you say otherwise: the labs use the **Free**
tier.

```bash
APPCONFIG_NAME="appcs-sketchcart-$RANDOM$RANDOM"   # unique across Azure: 5 to 50 characters; letters, digits and hyphens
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
echo "STORE_ID=$STORE_ID" >> .env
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
get_configuration_setting: Assistant:MaxResults = 3
```

The script reads the store two ways:

- The **provider**, `load(...)`, loads every setting that matches a selector into a dictionary. It takes the settings that have no
  label (the default) and removes the `Assistant:` prefix. In .NET the same job is `AddAzureAppConfiguration`; in Python it is `load`.
- The **client**, `AzureAppConfigurationClient(base_url=endpoint, credential=credential)`, reads one exact setting.
  `get_configuration_setting(key=..., label=...)` returns that one setting. `list_configuration_settings(...)` returns many, and
  `list_labels()` returns the label names. With no label, `get_configuration_setting` reads the unlabeled value.

Both get the same `credential`, and the code holds the store's address and no secret. Which credential decides whose identity it
is:

| Credential | Signs in as | Use it when |
|---|---|---|
| `DefaultAzureCredential` | tries several ways in turn, among them environment variables, the app's managed identity and your `az login`, and uses the first that works | the same code must run on your machine and on Azure with no change: this section |
| `ManagedIdentityCredential` | the app's managed identity, and nothing else | a rule says that no other authentication system may be used |
| `ChainedTokenCredential` | the credentials you list, tried in order | you want a chain you choose: it can allow other systems than the app's identity |
| `ClientSecretCredential` | a service principal, with a client id and a client secret | almost never: the secret is a credential you have to store |

On your machine `DefaultAzureCredential` finds your `az login`, and a deployed app would use its managed identity. The lab about
Key Vault references and managed identity below runs the web app with `ManagedIdentityCredential` as well.

If the data role has not applied yet, `load` keeps retrying: after 100 seconds, its default `startup_timeout`, it raises
`TimeoutError`. Wait a few minutes and run the script again.

Now change a value without touching the code: in the portal, set `Assistant:MaxResults` to `4` and run `python 01-read-settings.py`
again. Both parts of the output say 4. Set it back to `3`, because the next lab starts from there.

### Environment-specific settings with labels

A label gives one key a different value per environment. Add a `Production` value for `MaxResults` and a `Development` value for
`ResponseStyle`, and look at the store: the settings you added before have no label.

In the portal: **Configuration explorer**, the menu at the end of the row of `Assistant:MaxResults` > **Add value**, value `5`, label
`Production`. Do the same on the row of `Assistant:ResponseStyle`, value `detailed`, label `Development`. With commands:

```bash
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:MaxResults" --value 5 --label Production
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:ResponseStyle" --value detailed --label Development
az appconfig kv list --name "$APPCONFIG_NAME" --auth-mode login --key "Assistant:*" --fields key label value --output table
```

`python 01-read-settings.py` still prints 3, because it asks for no label.

A setting can also be structured. A key-value with the content type `application/json` holds a JSON object or list, and the
provider hands it to your code as a Python dict or list. Add the address of the back end for each environment as a JSON object, one
label each (a third environment, such as Test, would be one more label, not new keys), and a list of supported regions with no
label. The addresses are made up.

In the portal: **Configuration explorer** > **Create** > **Key-value**, three times, with these fields (copy the values from the
table):

| Key | Label | Content type | Value |
|---|---|---|---|
| `Assistant:Backend` | `Development` | `application/json` | `{"endpoint":"https://api-dev.sketchcart.example","timeoutSeconds":30}` |
| `Assistant:Backend` | `Production` | `application/json` | `{"endpoint":"https://api.sketchcart.example","timeoutSeconds":10}` |
| `Assistant:Regions` | leave empty | `application/json` | `["eastus2","westeurope"]` |

With commands:

```bash
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:Backend" --label Development \
  --content-type "application/json" --value '{"endpoint":"https://api-dev.sketchcart.example","timeoutSeconds":30}'
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:Backend" --label Production \
  --content-type "application/json" --value '{"endpoint":"https://api.sketchcart.example","timeoutSeconds":10}'
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:Regions" \
  --content-type "application/json" --value '["eastus2","westeurope"]'
az appconfig kv list --name "$APPCONFIG_NAME" --auth-mode login --key "Assistant:*" --fields key label content_type --output table
```

`02-read-labels.py` loads the unlabeled settings first, then the ones with the environment's label; a later selector wins when a key
appears twice. `APP_ENV` picks the label. `.env` says `Production`, and a value written in front of the command wins for that one
run:

```bash
python 02-read-labels.py
APP_ENV=Development python 02-read-labels.py
```

```
Environment: Production
Backend = {'endpoint': 'https://api.sketchcart.example', 'timeoutSeconds': 10}
MaxResults = 5
Regions = ['eastus2', 'westeurope']
ResponseStyle = concise
Backend endpoint: https://api.sketchcart.example; first region: eastus2
Labels in the store: ['Development', 'Production']
get_configuration_setting for Production: Assistant:Backend = {"endpoint":"https://api.sketchcart.example","timeoutSeconds":10}
list_configuration_settings for Production: ['Assistant:Backend', 'Assistant:MaxResults']
```

```
Environment: Development
Backend = {'endpoint': 'https://api-dev.sketchcart.example', 'timeoutSeconds': 30}
MaxResults = 3
Regions = ['eastus2', 'westeurope']
ResponseStyle = detailed
Backend endpoint: https://api-dev.sketchcart.example; first region: eastus2
Labels in the store: ['Development', 'Production']
get_configuration_setting for Development: Assistant:Backend = {"endpoint":"https://api-dev.sketchcart.example","timeoutSeconds":30}
list_configuration_settings for Development: ['Assistant:Backend', 'Assistant:ResponseStyle']
```

Each environment overrides only what differs: `Production` has no `ResponseStyle` of its own, so it keeps the unlabeled `concise`.
The provider turned the JSON values into a dict and a list. The last three lines come from the plain client, which gives the value
as stored, so `Backend` is text there: `get_configuration_setting` is the singular call and returns one setting, and the two `list_`
calls return collections. Labels are a convention of your code, not security: someone who must not read the Production values needs a
separate store.

### Key Vault references and managed identity with App Configuration

The store now has the settings of both environments, and the application still needs its API key.

Now the secret. Add a **Key Vault reference**: a key whose value is the secret's address in Key Vault, not the secret. The address in
`SECRET_URI` has no version, so the reference always means the latest version of the secret.

In the portal: **Configuration explorer** > **Create** > **Key Vault reference**. The key is `Secrets:AIApiKey`, the label stays
empty, and then you choose your subscription, this section's resource group, the key vault, the secret `ai-api-key` and its latest
version. With commands:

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
on the store, Secrets Officer on the vault). For a deployed application, the roles belong to its managed identity: **App
Configuration Data Reader** on the store and **Key Vault Secrets User** on the vault. Not an access key, a connection string or a
service principal secret: each is a credential to store.

If the secret is rotated in Key Vault, the provider has to read it again: its `secret_refresh_interval` option (seconds, at least
1) refreshes resolved secrets on a timer.

**Run it as a managed identity.** The web app from `setup.sh` has a `/settings` page that reads the store the way `02` and `03` do:
its environment's settings, the JSON `Backend`, and the secret behind the Key Vault reference (by length and last four characters).
Give the web app its identity first, then point it at the store, then give the identity its two roles. Before you start, open
`https://<your web app>/settings` in the browser (`echo "$HOST"` prints the web app's host name): it says
`AZURE_APPCONFIG_ENDPOINT is not set.`

In the portal:

1. On the web app, **Settings** > **Identity**, **System assigned**, **On**, **Save**.
2. **Settings** > **Environment variables** > **App settings** > **Add** `AZURE_APPCONFIG_ENDPOINT` (the store's endpoint) and
   `APP_ENV` with the value `Production`. Select **Apply**, and **Apply** again on the page. The app restarts. Open `/settings`.
3. On the store, **Access control (IAM)** > **Add role assignment**, **App Configuration Data Reader**, **Managed identity**, your
   web app.
4. On the key vault, the same with the role **Key Vault Secrets User**.

With commands, the same steps:

```bash
VAULT_ID=$(az keyvault show --name "$KEY_VAULT_NAME" --query id --output tsv)

# 1. Turn on the web app's system-assigned identity and keep its principal id.
PRINCIPAL_ID=$(az webapp identity assign --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --query principalId --output tsv)

# 2. Tell the app where the store is and which environment it is. Changing settings restarts the app, so it starts with the identity.
az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --settings AZURE_APPCONFIG_ENDPOINT="$AZURE_APPCONFIG_ENDPOINT" APP_ENV=Production --output none
```

Open `/settings` in the browser. The identity exists but has no role on the store or the vault yet, so the page says it could not read
App Configuration, and names the two roles it needs. (It tries for up to ten seconds before it answers; if the page does not answer
at once, the app is restarting: wait and reload.) Now give the identity both roles:

```bash
# 3. One role on the store and one on the vault, each at the scope of that one resource.
az role assignment create --role "App Configuration Data Reader" --assignee-object-id "$PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal --scope "$STORE_ID"
az role assignment create --role "Key Vault Secrets User" --assignee-object-id "$PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal --scope "$VAULT_ID"
```

Reload `/settings`:

```
Credential: DefaultAzureCredential
MaxResults = 5
Backend endpoint = https://api.sketchcart.example
AIApiKey arrived: 20 characters, ending in ...0001
```

A new role assignment can take a few minutes to apply (up to 15 for the store): until it does, the page keeps saying it could not
read App Configuration, so wait and reload. When it works, the web app signed in to App Configuration and to Key Vault as itself: no
key, no connection string and no client secret anywhere.

Now allow only the app's own identity. `ManagedIdentityCredential` tries nothing else, which is what a rule such as "no other
authentication system may be used" asks for. In the portal, add the app setting `MANAGED_IDENTITY_ONLY` with the value `1` and
apply it, or:

```bash
az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --settings MANAGED_IDENTITY_ONLY=1 --output none
```

When the app has restarted, reload `/settings`:

```
Credential: ManagedIdentityCredential
MaxResults = 5
Backend endpoint = https://api.sketchcart.example
AIApiKey arrived: 20 characters, ending in ...0001
```

It works on Azure, where the app has an identity. Run the same file on your machine with the same setting and it cannot: there is no
managed identity on a laptop for `ManagedIdentityCredential` to use, and it will not fall back to your `az login` the way
`DefaultAzureCredential` does. `webapp/app.py` does not read `.env`, so load it in the shell first. `set -a` exports the names; if
you loaded the file with `source .env` alone, run `export AZURE_APPCONFIG_ENDPOINT` as well:

```bash
set -a; source .env; set +a
MANAGED_IDENTITY_ONLY=1 python webapp/app.py
```

Open `http://localhost:8000/settings` in the browser. After a few seconds the page says that it could not read App Configuration: the
credential found no managed identity. Stop it with Ctrl+C. Run it again without `MANAGED_IDENTITY_ONLY`, and the page shows the
settings, signed in as you.

### Understanding dynamic refresh and sentinel keys

So far, every program was started after the last change in the store. A web application keeps running, so it has to look again.

**How an app reads settings.** The provider (`load`) reads the settings once and keeps them in memory. Calling `refresh()` checks the
store again, but only after the refresh interval has passed (30 seconds unless you change it), and returns at once before that. So
the app does not ask the store on every request: a request to the store on each call would add latency and use up the store's
request limit. A longer interval means fewer requests and slower pickup of a change; a shorter one means more requests and faster
pickup. Environment variables cannot do this: they are read when the app starts, so changing one means a restart.

**A sentinel key keeps a group of changes together.** Change all the settings you want to change first, then change one extra key, the
sentinel, last. The app watches only the sentinel, and when it changes the provider reloads every setting at once, so a running app
does not pick up half a change (an app that starts in the middle of your changes still loads what it finds). It also asks the store
about one key instead of many. In Python that is `refresh_on=[WatchKey("Assistant:Sentinel")]`.
The ASP.NET Core provider does the same with `refreshOptions.Register("SentinelKey", refreshAll: true)` and sets the interval with
`SetRefreshInterval`.

### Dynamic configuration refresh with a sentinel key

Create the flag, and the sentinel key that the app watches. In the portal: **Feature management** > **Feature flags** > **Create** >
**Switch**, turn **Enable feature flag** off, name it `AIEnabled` and leave the label empty. Then **Configuration explorer** >
**Create** > **Key-value**: `Assistant:Sentinel` with the value `1` and no label. Later in this lab you turn the flag on with the
switch in its row, change the `Production` value of `Assistant:MaxResults` to `8`, and then the sentinel to `2`.

With commands (a flag made with `az appconfig feature set` starts turned off):

```bash
az appconfig feature set --name "$APPCONFIG_NAME" --auth-mode login --yes --feature AIEnabled
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:Sentinel" --value 1
```

Start the application. It is a small Flask app with one route, `/assistant`:

```bash
python 04-feature-flag.py
```

Open `http://localhost:8000/assistant` in the browser. For the `az` commands below, use another terminal (run
`set -a; source .env; set +a` there too).

```
AI assistant is not available.
Layout: none
Environment: Production · MaxResults: 5
```

Turn the flag on, wait ten seconds and reload the page. Nothing is restarted or redeployed:

```bash
az appconfig feature enable --name "$APPCONFIG_NAME" --auth-mode login --yes --feature AIEnabled
sleep 10
```

```
AI assistant is available.
Layout: none
Environment: Production · MaxResults: 5
```

`az appconfig feature disable` turns it off again; in the portal, use the switch in the flag's row under **Feature management** >
**Feature flags**. What happens:

- App Configuration does not push anything. On each request the app calls `config.refresh()`, which returns at once until
  `refresh_interval` has passed (10 seconds in this file; the default is 30) and only then asks the store whether a flag changed.
  The interval counts from the last check (the first one is the load at the start), not from your change, so a reload right after a
  change can already show it. `sleep 10` is only the safe way to be sure.
  A running app that gets no requests never checks. A longer interval means fewer requests to the store and a slower pickup of a
  change.
- `feature_flag_enabled=True` loads the flags; `feature_flag_refresh_enabled=True` makes `refresh()` watch them. Flags do not need
  a sentinel key.
- `FeatureManager.is_enabled("AIEnabled")` answers from the flags the provider holds. A flag the store does not have counts as off.
- Settings reload on their own track, through the sentinel: `refresh_on=[WatchKey("Assistant:Sentinel")]` makes `refresh()` watch
  that one key, as the steps further down show. Settings do not come from environment variables here: an environment variable is
  fixed when the app starts.
- If a check fails (no network, or the request limit of a Free store: HTTP 429), the app writes a warning and goes on with the
  values it has in memory. `on_refresh_error` does that; without it, `refresh()` raises and the page answers with a server error.
- A Free store counts every request toward its 1,000 a day, refresh checks included. Do not leave the app running against it.
- Deployed, the same code runs as the web app's managed identity, which needs the **App Configuration Data Reader** role on the
  store (the lab about Key Vault references and managed identity gave it). The last lab of this section opens the web app's
  `/assistant` page.

**Change several settings together, with a sentinel.** Change a setting and nothing happens, because the app watches only the
sentinel. Change the setting, wait longer than the refresh interval and reload the page: the value has not moved. Then change the
sentinel, last, and the next check after the interval reloads every setting at once:

```bash
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:MaxResults" --label Production --value 8
sleep 10
```

Reload the page:

```
Environment: Production · MaxResults: 5
```

(That is the last line of the answer.) `MaxResults` is 8 in the store, and the app still says 5. Now publish the change:

```bash
az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --key "Assistant:Sentinel" --value 2
sleep 10
```

Reload the page:

```
Environment: Production · MaxResults: 8
```

The order is the point: with 100 settings to change, you write all 100 first and the sentinel last, and the app sees them all
together. If the app reloaded as soon as any single key changed, it could read a half-finished change, and Microsoft Learn notes
that watching one sentinel key also means fewer requests to the store than watching every key.

### Feature flags: targeted rollout and variants

This lab starts where the sentinel lab ended: the flag `AIEnabled` is on, the sentinel is there and `04-feature-flag.py` is running.
If you start here, run `./start-at.sh rollout`, load `.env`, set up Python and run `python 04-feature-flag.py`.

**Roll the flag out to a group.** A flag can say who gets the feature. In the portal, open the store, then
**Feature management** > **Feature flags**, and edit `AIEnabled`. In the **Edit feature flag** dialog:

1. Keep **Enable feature flag** selected, then select **Rollout** and **Audience**.
2. Select **Override by Groups**.
3. Under **Default Percentage**, enter `0`. Under **Include Groups**, set **Name** to `Pilot` and **Percentage** to `100`.
4. Select **Review + update**, and then **Update**.

The flag now has a targeting filter: it is on for everyone in the `Pilot` group and for none of the other users, because their
default percentage is 0. Raise the default percentage and that share of everyone else gets the feature too. The filter lives in the
store; the app only asks `is_enabled("AIEnabled")`. What it adds is who is asking: `04-feature-flag.py` builds a `TargetingContext`
from the query (`user` and `group`) with a `targeting_context_accessor`. In a real app that comes from the signed-in user.

Wait ten seconds and reload `http://localhost:8000/assistant`, with no user. It says `AI assistant is not available.`: the flag is
enabled, but the rule has nobody to choose. Then open it as two different callers:

- `http://localhost:8000/assistant?user=sam&group=Pilot`

  ```
  AI assistant is available.
  Layout: none
  Environment: Production · MaxResults: 8
  ```

- `http://localhost:8000/assistant?user=lee`

  ```
  AI assistant is not available.
  Layout: none
  Environment: Production · MaxResults: 8
  ```

Same app, same flag, two answers. Now open `http://localhost:8000/assistant?user=lee&group=Pilot`: Lee gets the assistant too,
because this lab believes whatever the address says. In a real app, the group must come from the sign-in, never from something the
visitor can change.

**Give different groups different layouts.** A variant feature flag holds named variants and says who gets which. In the portal,
under **Feature management** > **Feature flags**, create a feature flag named `AssistantLayout` and choose **Experiment**:

1. Add two variants, `Compact` with the value `"compact"` and `Full` with the value `"full"`, and make `Compact` the default variant.
2. Under allocation, leave all of the traffic on `Compact`.
3. Under **Allocation overrides**, select **Override by Groups**, and give the group `Support` the variant `Full`.
4. Make sure the flag is enabled, and create it.

The Azure CLI has no command for variants (`az appconfig feature` can set, enable, disable and filter a flag), so the portal makes
this one. The app asks `features.get_variant("AssistantLayout")` and prints the variant's name. Wait ten seconds and open:

- `http://localhost:8000/assistant?user=sam&group=Support`

  ```
  AI assistant is not available.
  Layout: Full
  Environment: Production · MaxResults: 8
  ```

- `http://localhost:8000/assistant?user=lee`

  ```
  AI assistant is not available.
  Layout: Compact
  Environment: Production · MaxResults: 8
  ```

The two flags are independent: `sam` is not in the `Pilot` group, so the assistant is off for them, and in the `Support` group, so
they get the `Full` layout. Now change who gets what, without touching the code. First open
`http://localhost:8000/assistant?user=ana&group=Sales`: the layout is `Compact`. Then, in the portal, edit `AssistantLayout` and add
a second group override, `Sales`, with the variant `Full`. After ten seconds, reload Ana's page: `Layout: Full`. The assignments of
layouts to groups are data in the store.

**The same store, read from Azure.** The web app's `/assistant` page has the same sentinel, flags and interval. It needs the web app
steps of the lab about Key Vault references and managed identity. Open `https://<your web app>/assistant?user=sam&group=Pilot`:

```
AI assistant is available.
MaxResults: 8
```

## Clean up

```bash
az group delete --name rg-demo-ai200-appconfig --yes --no-wait
```

**Coming back later?** `./setup.sh` makes the vault and the web app again. `./start-at.sh labels`, `keyvault`, `flags` or `rollout` also makes
what the labs before yours make (the table above).

The App Service plan costs money for every hour it exists, even when nothing uses it, so delete the group when you finish. A Free
App Configuration store costs nothing; a store created with the CLI's default (Standard) bills per day while it exists, which is
why the lab says `--sku Free`. A deleted key vault is kept in a soft-deleted state and holds its name for the retention period (90
days unless you chose another); the names here are random, so this does not get in the way. To remove it for good, once the group is
gone:

```bash
az keyvault purge --name "$KEY_VAULT_NAME"
```
