# 2A · Azure Key Vault

An application needs secrets: here, the API key of an AI service. This section keeps that key out of the code and out of the app's
settings: it lives in Azure Key Vault, and the application reads it with its own identity. The key in this section is an obviously
fake one (`fake-ai-api-key-0001`), so nothing here needs a real AI deployment.

![What you build in this section: a key vault with one secret, read by your scripts and by a web app with its own managed identity, by an SDK call or a Key Vault reference](images/what-you-build.png)

## Starting state

This section starts from a web app that already runs. `setup.sh` makes it, because App Service is taught in its own section:

- a resource group (`rg-demo-ai200-m2-keyvault`),
- an App Service plan and a Linux web app that runs [`webapp/`](webapp/), a small Flask app with two pages: `/` says whether its
  `AI_API_KEY` setting is configured (at the start it says it is not), and `/secret` reads a secret from Key Vault with the SDK
  (at the start it has no vault to read).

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
| Why application secrets belong in Azure Key Vault | [`bad-example/Dockerfile`](bad-example/Dockerfile) and the README section below |
| Create a key vault and store a secret | no files: the commands are in the README section below |
| Retrieve a Key Vault secret using Python and managed identity | [`01-read-secret.py`](01-read-secret.py), [`webapp/`](webapp/) and the README section below |
| Use Key Vault references in Azure App Service | [`webapp/`](webapp/) and the README section below |
| Secret versions, rotation and application refresh | [`02-secret-versions.py`](02-secret-versions.py), [`webapp/`](webapp/) and the README section below |

### Why application secrets belong in Azure Key Vault

An application needs its secret while it runs, and the secret should not leave a copy in any place that does not need it. Where you
keep the key decides what else can read it. Here is the fake key of this section in five places, with four questions for each:

| Where the key lives | In Git history? | In the container image? | Reaches the running app? | Changes without a redeploy? |
|---|---|---|---|---|
| In the source code | yes | yes | yes | no: new code |
| A Dockerfile `ENV` line | yes: the Dockerfile is in Git | yes: it stays in the image's configuration | yes | no: a rebuild |
| A GitHub repository secret | no | no | no: only the workflow job that uses it sees it | no |
| A plain app setting (portal or CLI) | no | no | yes: as an environment variable | yes: edit the setting and the app restarts |
| Key Vault | no | no | yes: by an SDK read or a Key Vault reference | yes: a new version of the secret |

What the table says in words:

- **A GitHub secret protects the build and deploy job, not the running app.** The container never sees it unless the job writes it
  somewhere the container reads, such as an app setting or the vault.
- **A Dockerfile `ENV` line travels with every copy of the image.** Anyone who can pull the image can read the key, and one image
  cannot carry a different key for each environment.
- **A plain app setting is outside Git and reaches the container.** It belongs to one web app, so each environment can hold its
  own value. It is a plain value, though: whoever can open the app's configuration can read it, so limit who can view and change it.
  A vault adds what a setting does not: versions, its own list of who may read, and one place that several apps read from.
- **A Kubernetes secret or a container's environment variable is a copy that lives with one cluster or one container.** Rotating the
  key means finding and changing every copy, so neither is a central secret store.
- **Azure App Configuration (the next section) is not a secret store either.** It holds settings and flags, and for a secret it
  holds a Key Vault reference: a pointer, not the value.
- **Never copy the secret at deploy time** (into a build argument, an exported file or the app's configuration). It becomes a snapshot,
  and the app keeps using it after the secret is rotated, until you redeploy.

To see the Dockerfile row for yourself, build the one-line image in [`bad-example/`](bad-example/). This part is optional and needs
Docker running:

```bash
docker build --tag kv-bad-example bad-example/
docker image inspect kv-bad-example --format '{{json .Config.Env}}'
docker history --no-trunc kv-bad-example
docker image rm kv-bad-example
```

The `inspect` command lists the image's environment variables, and `AI_API_KEY=fake-ai-api-key-0001` is one of them. The history
lists the layers with the instruction that made each, and the `ENV` line that wrote the key is there too. The last command removes
the image.

**Who may read the secret.** Three things decide it: who the app is (an identity), what that identity may do (a role), and how it
asks (an SDK call or a reference).

- **The identity** is the web app's system-assigned managed identity. Azure creates it with the app, removes it with the app and
  manages its credentials, so there is nothing to store or rotate. The other way, a client id and a client secret kept in
  environment variables, is a stored credential: the very thing you are trying to keep out of the app.
- **The role** is an Azure role assignment, because the vault in the next lab uses Azure role-based access control. A vault
  access policy does nothing on such a vault. Four built-in roles matter here:

  | Role | What it allows |
  |---|---|
  | Key Vault Secrets User | read secret contents |
  | Key Vault Secrets Officer | any action on the secrets of the vault, except managing permissions (it can read too) |
  | Key Vault Administrator | every data operation on the vault and on all its keys, secrets and certificates |
  | Key Vault Reader | read the metadata of the vault and its objects, not secret contents or key material |

  An application that only reads a secret needs **Key Vault Secrets User**, and nothing more.
- **The scope** is the vault. A role assigned to the subscription applies to every vault in it. A role assigned at the vault reads
  every secret in that vault, so Microsoft Learn advises one vault per application per environment (development, pre-production,
  production), with roles assigned at the vault, not on single secrets.
- **The ask** is an SDK read by name (`get_secret(name)`), which returns the latest version, or a Key Vault reference in an app
  setting. Both are in the labs below.

A Container App can use the same direct SDK pattern. First enable its system-assigned managed identity (`az containerapp identity
assign --name <app> --resource-group <group> --system-assigned`), then grant that principal `Key Vault Secrets User` on the RBAC-enabled
vault, wait for the role assignment, and call `SecretClient.get_secret(name)` at runtime with no version. This is the same identity,
authorization and read sequence demonstrated below with App Service. A fresh SDK lookup can follow a rotated secret without a new
container image or deployment; an application-side cache needs its own refresh strategy. Container Apps' platform-managed Key Vault
references have a separate refresh mechanism, which section 3A discusses. See [managed secrets in Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/manage-secrets).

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

Check which permission model the vault uses:

```bash
az keyvault show --name "$KEY_VAULT_NAME" --query properties.enableRbacAuthorization --output json
```

```
true
```

With Azure RBAC on, a role assignment is the permission. The Azure CLI reference for `--enable-rbac-authorization` says that the
access policies in the vault's properties are then ignored, so an access policy you add does not let anyone read a secret.

A new role assignment takes a few minutes to apply. Then store the fake key as a secret; the command prints the secret's address,
not its value:

```bash
az keyvault secret set --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --value "fake-ai-api-key-0001" \
  --query id --output tsv
```

```
https://<vault-name>.vault.azure.net/secrets/ai-api-key/<version>
```

The last part of the address is the secret's version. The lectures on references and versions use it.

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

The script prints the length and the last four characters, never the whole value. Look at the two lines that do the work:
`SecretClient(vault_url=..., credential=DefaultAzureCredential())` and `client.get_secret(secret_name)`. There is no key in the code,
and no `version=` argument, so the call returns the latest version. Its credential is `DefaultAzureCredential`, and the same line of
code works in two places:

| Where it runs | Which identity it uses | Which role it needs |
|---|---|---|
| Your machine | your `az login` account | the **Key Vault Secrets Officer** role from the lab above (it can read secrets too) |
| An app deployed on Azure (App Service, Container Apps, a VM) | the app's managed identity | **Key Vault Secrets User**: it only reads secret values |

`DefaultAzureCredential` tries several ways to sign in and uses the first that works; on Azure that includes the app's managed
identity, and on your machine your `az login`. A managed identity has no password to store or rotate: Azure manages it.

A role granted to one identity does not help another. Run the script as an account with no role on the vault and it prints
`Key Vault answered 403 Forbidden`: the sign-in worked (the token is real), but the identity is not authorized.

Now run the same read on Azure. The web app has a `/secret` page that does what the script does. Do the steps in this order, because
each one needs the one before it: the role assignment needs the identity's principal id, and the SDK read needs the role.

```bash
HOST=$(az webapp show --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" --query defaultHostName --output tsv)

# 1. Turn on the web app's system-assigned identity and keep its principal id.
PRINCIPAL_ID=$(az webapp identity assign --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --query principalId --output tsv)

# Tell the page which secret to read. Changing a setting restarts the app, so it starts with the identity in place.
az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --settings KEY_VAULT_NAME="$KEY_VAULT_NAME" SECRET_NAME="$SECRET_NAME" --output none

curl "https://$HOST/secret"
```

```
<p>Key Vault answered 403 Forbidden.</p>
```

If the page does not answer at once, the app is restarting: wait a few seconds and call it again. The identity exists and the
sign-in works, but it has no role on the vault yet. Give it the role that reads secrets, at the vault:

```bash
# 2. Grant the identity the read role at the vault.
az role assignment create --role "Key Vault Secrets User" --assignee-object-id "$PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal --scope "$VAULT_ID"

# 3. Read the secret with the SDK. A new role assignment takes a few minutes to apply: if it still says 403, wait and call again.
curl "https://$HOST/secret"
```

```
<p>Read by SDK: version <version>, ending in ...0001.</p>
```

It is the same code with a different identity: on Azure, `DefaultAzureCredential` finds the web app's managed identity, and no key
is stored anywhere. Do not do this instead: a client id and a client secret in environment variables is a stored credential.
`DefaultAzureCredential` would pick it up and it would work, but it is a secret you must store, protect and rotate, which a managed
identity avoids.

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

Getting a web app to use a reference takes five steps, and the order matters: the identity must exist before it can be given a
role, the role must be in place before the reference can resolve, and the code that needs the setting comes last.

**Step 1 of 5, create the web app.** `setup.sh` did.

**Step 2 of 5, assign its identity.** The lab above did. If your shell lost the principal id, get it again:

```bash
PRINCIPAL_ID=$(az webapp identity show --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" --query principalId --output tsv)
```

**Step 3 of 5, grant the identity access to the vault.** The lab above did this too. Check that the role is there:

```bash
az role assignment list --assignee "$PRINCIPAL_ID" --scope "$VAULT_ID" --query "[].roleDefinitionName" --output tsv
```

```
Key Vault Secrets User
```

If you skipped the lab above, one command does steps 2 and 3 together:

```bash
az webapp identity assign --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --scope "$VAULT_ID" --role "Key Vault Secrets User"
```

**Step 4 of 5, add the references to the app settings.** Write the reference as the setting's value. A reference without a version
always follows the latest version of the secret:

```bash
SECRET_URI="https://$KEY_VAULT_NAME.vault.azure.net/secrets/$SECRET_NAME"
az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --settings AI_API_KEY="@Microsoft.KeyVault(SecretUri=$SECRET_URI)"
```

The address ends with the secret's name and has no version after it. The output lists the app's settings: `AI_API_KEY` holds the
reference text, not the secret. The reference can also be written as
`@Microsoft.KeyVault(VaultName=$KEY_VAULT_NAME;SecretName=$SECRET_NAME)`, which means the same thing.

Not every setting is a secret. Add an ordinary setting beside the reference, the way you would for a model version:

```bash
az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --settings MODEL_VERSION="demo-1" --output none
```

You can also add it in the portal: open the web app, then **Settings** > **Environment variables** > **App settings** > **Add**.
A setting like this is the right place for a value that is not secret, and a Key Vault reference for a value that is. Not a Dockerfile
`ENV` line (that needs a rebuild to change), and not a password written into a connection string: App Service accepts a Key Vault
reference as the value of a connection string too.

**Step 5 of 5, run the code.** The code comes last, so that it starts with the settings already resolved. `setup.sh` put the page
there before the references existed; changing a setting restarts the app, and it starts again with them resolved. Call the page:

```bash
curl "https://$HOST"
```

```
<p>AI_API_KEY is configured, ending in ...0001.</p><p>MODEL_VERSION = demo-1</p>
```

The page shows the plain setting in full and the secret only by its last four characters. If it does not say that yet, the app may
still be restarting: wait a little and call it again. To see that a reference resolved, or why it did not:

- In the portal, open the web app, then **Settings** > **Environment variables** > **App settings** and edit `AI_API_KEY`: the dialog
  shows the resolution status, including any error.
- Or use **Diagnose and solve problems** > **Availability and Performance** > **Web app down**, and search for
  **Key Vault Application Settings Diagnostics**.

If a reference cannot be resolved (the identity has no role, the secret does not exist, or the syntax is wrong), App Service does not
fail: it gives the app the reference text itself. The page then says `AI_API_KEY is set, but it is still the reference text`.

In a function app the same five steps apply, with the same reference line in its application settings, and the code is deployed
last. The Azure Functions section (`M5-event-driven-applications/5C-functions`) does them in that order, with `func azure functionapp
publish` as the last step.

### Secret versions, rotation and application refresh

Setting a secret again does not overwrite it: the vault adds a new version under the same name. How soon an application uses the new
version depends on how it reads the secret. This lab runs three readers of one secret and rotates it under them: the SDK page
`/secret`, the `AI_API_KEY` reference you made above, and a second setting that is pinned to one version. First pin the second
setting to the current version, which is the last part of the secret's address:

```bash
PINNED_URI=$(az keyvault secret show --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --query id --output tsv)
az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
  --settings AI_API_KEY_PINNED="@Microsoft.KeyVault(SecretUri=$PINNED_URI)" --output none
```

Now rotate: add a second version, with an expiry date a year from now, and list the versions. The date format is `Y-m-d'T'H:M:S'Z'`
in UTC; the Python line below only works the date out for you:

```bash
EXPIRES=$(python -c "import datetime as d; print((d.datetime.now(d.timezone.utc) + d.timedelta(days=365)).strftime('%Y-%m-%dT%H:%M:%SZ'))")
az keyvault secret set --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --value "fake-ai-api-key-0002" \
  --expires "$EXPIRES" --query id --output tsv
az keyvault secret list-versions --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --query "[].id" --output tsv
python 02-secret-versions.py
```

```
ai-api-key has 2 version(s), newest first:
  <version-2>  created <date and time>  enabled=True
  <version-1>  created <date and time>  enabled=True
get_secret('ai-api-key') without a version returned: <version-2>
get_secret('ai-api-key', version='<version-1>') ends in ...0001
get_secret('ai-api-key') ends in ...0002
```

Asking for a secret by name alone returns the latest version, and listing versions never shows their values. Asking for a
version returns that version, and it keeps returning it after a newer one exists: a read that names a version never follows a
rotation. Old versions stay in the vault; you can turn one off, but not delete it.

Now look at the readers on Azure:

```bash
curl "https://$HOST/secret"
```

```
<p>Read by SDK: version <version-2>, ending in ...0002.</p>
```

```bash
curl "https://$HOST"
```

```
<p>AI_API_KEY is configured, ending in ...0001.</p><p>AI_API_KEY_PINNED is configured, ending in ...0001.</p><p>MODEL_VERSION = demo-1</p>
```

The SDK page should show the new version because it asks the vault on every call. The versionless `AI_API_KEY` on `/` may still
show `...0001` until App Service refetches its cached reference; the pinned `AI_API_KEY_PINNED` still selects the original version.
If the versionless reference has already refreshed, show the actual result rather than recreating the old output.

What each reader did, and why:

- **Code that calls Key Vault** (`01-read-secret.py`, the `/secret` page) gets the latest version on every `get_secret` call. If the
  app keeps the value in memory (as it should, to avoid calling the vault on every request), it sees the new version when it reads
  again. So keep the value for a short time and read again. A cache that lasts as long as the rotation period, 30 days say, can
  hand out a credential that has already been replaced.
- **An App Service or Functions Key Vault reference without a version**: the Learn page "Use Key Vault references as app settings" says the app
  "begins using the latest version within 24 hours", because App Service caches the value and refetches it every 24 hours. Any
  configuration change to the app restarts it and refetches every referenced secret at once. You can also force it with an
  authenticated POST request to the refresh endpoint that page names:

  ```bash
  APP_ID=$(az webapp show --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" --query id --output tsv)
  az rest --method post \
    --url "https://management.azure.com$APP_ID/config/configreferences/appsettings/refresh?api-version=2022-03-01"
  ```

  Then call the page again:

  ```bash
  curl "https://$HOST"
  ```

  ```
  <p>AI_API_KEY is configured, ending in ...0002.</p><p>AI_API_KEY_PINNED is configured, ending in ...0001.</p><p>MODEL_VERSION = demo-1</p>
  ```

  `AI_API_KEY` moved to `...0002`. If it still shows `...0001`, the refresh has not finished: wait a little and call again.
- **A reference that names a version** (`SecretVersion=…`, or the version at the end of the `SecretUri`, like `AI_API_KEY_PINNED`)
  keeps using that version. It never follows a rotation, and the only way to move it is to change the setting by hand.

Key Vault stores versions and sends notifications; it does not change the credential at the service that issued it. Rotating a
database password is three separate jobs: make the new password at the database, store it as a new version, and let applications
notice. Key Vault gives you the parts that are its own: versions, an expiry date and a notification. Give the secret an expiry
date, as above (`--expires`): thirty days before that date Key Vault publishes a `Microsoft.KeyVault.SecretNearExpiry` event to
Event Grid. A function that listens for it makes the new password, adds the new version to the vault and updates the database.
The [rotation tutorial for resources with one set of authentication credentials](https://learn.microsoft.com/en-us/azure/key-vault/secrets/tutorial-rotation)
builds that workflow for a SQL Server password. It warns that the vault and database can briefly disagree while the workflow updates
both. A versionless reference alone guarantees neither immediate adoption nor zero downtime. Where the issuing service supports
overlapping credentials, plan the transition and verify the new credential before retiring the old one; otherwise plan for retries
and recovery. Prefer managed identity directly against a backing service when supported. The application's part is to read by name
and read again. Nothing fires during this lab: the expiry date is a year away.

The automatic rotation policy of Key Vault belongs to cryptographic keys, not to a database password stored as a secret. It creates a
new key version on a schedule (`az keyvault key rotation-policy update`), and it cannot change a password at a database. A
database password needs the workflow above, which updates the database and the vault together, and an application that reads by
name and reads again.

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
