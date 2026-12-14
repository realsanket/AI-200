# 1C · Containers on Azure App Service

You host a container on Azure App Service: a plan and a web app that run a private image from your registry, pull it with the app's own managed identity instead of a password, and are configured with app settings, a health check and a live log stream. The example is a hosted Python API, the **version page** with three endpoints:

![What you build in this section: an App Service web app that pulls the version page from your registry with its managed identity](images/what-you-build.png)

| Endpoint | Answers |
|---|---|
| `/` | the version and the welcome message (`APP_MESSAGE`), and which instance answered |
| `/health` | `{"status": "ok"}`, what a health check calls |
| `/config` | the non-sensitive settings, and whether a secret is configured: `secret_set` is `true` or `false`, and the value of `APP_SECRET` is never shown |

## Starting state

This section starts from a registry that already holds the image `version-page:1.0`, because Azure Container Registry is taught in its own section. `setup.sh` makes that starting point: the resource group `rg-demo-ai200-m1-appsvc`, a Basic registry, and the image built in it with `az acr build`. It creates no App Service resource: the plan, the web app and its identity are what the labs create. It writes the registry's name and login server to `.env` (no secret in it).

```bash
az login
./setup.sh
source .env
```

`./setup.sh [resource-group] [location]` takes the group and the location (default `eastus2`) if you want others. Run every command from this folder, in one Bash terminal; in a new terminal, run `source .env` again.

## Lectures

| Lecture | Files |
|---|---|
| Azure App Service: the web app and its plan | no files: a concept |
| Deploy a Python container to App Service | `setup.sh`, `Dockerfile`, `app.py`, `requirements.txt` |
| Azure managed identities explained | no files: a concept |
| Pull a private container image using managed identity | this README: the second lab |
| Environment variables, secrets, health checks and log stream | `app.py` (`/config`, `/health`), this README: the log switches table |

### Deploy a Python container to App Service

An **App Service plan** is the machine you pay for: its operating system, its size, its price. A **web app** is your app running on a plan. Create a Linux plan, then a web app that runs the image from your private registry.

In the portal: **Create a resource**, **Web App**, with **Publish** set to Container and **Operating System** to Linux. On the **Container** tab choose Azure Container Registry, your registry, the image `version-page` and tag `1.0`. The tab also has an **Identity** field: when you have a managed identity, pick it there instead of using the registry's admin credentials. The same in the CLI. The web app name becomes `<name>.azurewebsites.net`, so it must be unique across Azure:

```bash
PLAN=plan-version-page
APP="version-page-$RANDOM$RANDOM"
printf 'PLAN=%s\nAPP=%s\n' "$PLAN" "$APP" >> .env

az appservice plan create --name "$PLAN" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" \
  --is-linux --sku B1
```

A private image needs credentials to pull. This lab starts with the registry's **admin user**, the quick way: one shared username and password with full access, disabled by default. The next lab replaces it with the app's own identity and turns it off again. The password goes into a shell variable, never into a file:

```bash
az acr update --name "$REGISTRY" --admin-enabled true --output none
ACR_USER=$(az acr credential show --name "$REGISTRY" --query username --output tsv)
ACR_PASSWORD=$(az acr credential show --name "$REGISTRY" --query "passwords[0].value" --output tsv)

az webapp create --resource-group "$RESOURCE_GROUP" --plan "$PLAN" --name "$APP" \
  --container-image-name version-page:1.0 \
  --container-registry-url "https://$LOGIN_SERVER" \
  --container-registry-user "$ACR_USER" \
  --container-registry-password "$ACR_PASSWORD" \
  --output none
```

This is the quick way, and not a way to leave an app: the registry's admin user (a shared account with full access) and its password, stored with the app. The next lab replaces both. List the stored names (names only, no values):

```bash
az webapp config appsettings list --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --query "[?starts_with(name, 'DOCKER_REGISTRY_SERVER')].name" --output tsv
```

The registry's address, user name and password are kept in settings named `DOCKER_REGISTRY_SERVER_URL`, `DOCKER_REGISTRY_SERVER_USERNAME` and `DOCKER_REGISTRY_SERVER_PASSWORD`. App Service does not expose these names to your app.

With `--container-registry-url`, the image name is given without the registry. Read the app's address and open it. The first start has to pull the image, so give it a few minutes and reload:

```bash
HOST=$(az webapp show --resource-group "$RESOURCE_GROUP" --name "$APP" --query defaultHostName --output tsv)
echo "HOST=$HOST" >> .env
echo "https://$HOST"
curl "https://$HOST/"
```

The page does not load yet. App Service only guesses that a container listens on port 80 or 8080, and the version page listens on 8000. Tell it which port to forward requests to. The setting restarts the app:

```bash
az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" --settings WEBSITES_PORT=8000 --output none
curl "https://$HOST/"
curl "https://$HOST/health"
```

After a minute the page answers: `Version 1.0`, the welcome message `Welcome`, and `Answered by` with the instance's name. `/health` returns `{"status":"ok"}`. The image was built in Azure, so it is `linux/amd64` whatever computer you use. A plan costs money for every hour it exists, even when the app is stopped.

`WEBSITES_PORT` is an **app setting**, the first of several you set in this section. App Service hands app settings to the container as environment variables, which is how the last part of this section configures the app. `WEBSITES_PORT` is the exception: App Service reads it itself, to know which port to send requests to, and does not pass it into the container.

### Pull a private container image using managed identity

The web app proves who it is with an identity Azure manages for it, and the registry checks that identity's role, so no password is stored anywhere. Four steps: switch on the app's system-assigned identity, give it the **AcrPull** role on the registry (pull only), tell the app to use the identity for pulls, and make sure the registry accepts it.

```bash
PRINCIPAL_ID=$(az webapp identity assign --resource-group "$RESOURCE_GROUP" --name "$APP" --query principalId --output tsv)
REGISTRY_ID=$(az acr show --resource-group "$RESOURCE_GROUP" --name "$REGISTRY" --query id --output tsv)

az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$REGISTRY_ID"

az webapp config set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --generic-configurations '{"acrUseManagedIdentityCreds": true}' --output none

az acr config authentication-as-arm show --registry "$REGISTRY"
```

The last command shows that the registry accepts Microsoft Entra (ARM audience) tokens, which is the default: managed identity pulls fail with an `UNAUTHORIZED` "token validation failed" error without it. If it is disabled, `az acr config authentication-as-arm update --registry "$REGISTRY" --status enabled` turns it on. The identity exists as soon as you switch it on, but the app uses it for pulls only because of `acrUseManagedIdentityCreds`.

The role depends on the registry's permission mode. This registry uses classic RBAC, so the role is `AcrPull`. On a registry with ABAC repository permissions the same step uses the role `Container Registry Repository Reader`: only the `--role` value changes. Either way the identity gets pull rights only.

This lab uses the app's **system-assigned** identity: it is created by a switch on the app and deleted with the app. A **user-assigned** identity is a separate resource that you create once and attach to one or more apps. If your app uses a user-assigned identity, also tell it which identity to use for pulls, with the identity's client ID:

```bash
az webapp config set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --generic-configurations '{"acrUserManagedIdentityID": "<client-id>"}'
```

In the portal, the same choice is in **Deployment Center**, on the **Containers** tab: under **Authentication**, choose **Managed Identity**.

Now take the password away: delete the stored registry credentials from the app and turn the registry's admin user off. Do it in this order. Turning the admin user off first would break an app that still uses it.

```bash
az webapp config appsettings delete --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --setting-names DOCKER_REGISTRY_SERVER_USERNAME DOCKER_REGISTRY_SERVER_PASSWORD --output none
az acr update --name "$REGISTRY" --admin-enabled false --output none
```

Prove that no static credential is left:

```bash
az webapp config appsettings list --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --query "[?starts_with(name, 'DOCKER_REGISTRY_SERVER')].name" --output tsv
az acr show --name "$REGISTRY" --query adminUserEnabled --output tsv
```

The first command lists no user name setting and no password setting. A `DOCKER_REGISTRY_SERVER_URL` entry may remain: it is an address, not a credential. The second prints `false`: the admin user is off.

Four ways would not meet "no stored credentials": the registry's admin user, a registry password in the app settings (both removed above), credentials written into the Dockerfile (they end up in the image and in source control), and an ACR webhook (it sends a notice after a push and authenticates nobody). An identity with a role assignment is the one that stores nothing.

An unchanged app may simply reuse the image layers already on its disk, so prove the pull with a new tag. Build version 1.1 in the registry and point the app at it. App Service restarts the app and pulls the new image:

```bash
az acr build --registry "$REGISTRY" --image version-page:1.1 --build-arg IMAGE_TAG=1.1 .
az webapp config container set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --container-image-name "$LOGIN_SERVER/version-page:1.1"
curl "https://$HOST/config"
```

`/config` now reports `"image_tag":"1.1"`: the app pulled a private image with no password anywhere. A new role assignment can take a few minutes to reach the pull. If the first attempt fails, wait and try again before putting a password back.

### Environment variables, secrets, health checks and log stream

**App settings** reach the app as environment variables when it starts, so one image runs everywhere with different settings. `app.py` reads two of them, `APP_MESSAGE` and `APP_SECRET`. Any change to a setting restarts the app. Set both; the secret is read without echo, so it never appears on screen or in your shell history, and any made-up value works:

```bash
az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --settings APP_MESSAGE="Hello from App Service" --output none
read -rs APP_SECRET_VALUE
az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --settings APP_SECRET="$APP_SECRET_VALUE" --output none
unset APP_SECRET_VALUE
```

`--output none` matters: without it the command prints every setting with its value. After the restart:

```bash
curl "https://$HOST/config"
curl "https://$HOST/"
```

```text
{"app_message":"Hello from App Service","image_tag":"1.1","secret_set":true,"version":"1.0"}
```

`/config` says the secret exists; the value is never in the response. The portal hides setting values by default (**Settings > Environment variables**), but anyone who can edit the app can show them, and `az webapp config appsettings list` prints values in plain text. List names only:

```bash
az webapp config appsettings list --resource-group "$RESOURCE_GROUP" --name "$APP" --query "[].name" --output tsv
```

Settings are encrypted when stored. In this lab the secret value sits in the setting itself, to keep the lab small. A case that forbids a secret in app configuration wants a **Key Vault reference** instead: the setting holds `@Microsoft.KeyVault(SecretUri=https://<vault>.vault.azure.net/secrets/<name>)`, the web app's managed identity reads the vault (with the role `Key Vault Secrets User`), and the app still reads a normal environment variable. The other places are wrong ones: a Dockerfile `ENV` line is stored in the image, where anyone who can pull the image can read it; a GitHub secret belongs to GitHub Actions, not to the running app; and a Helm chart package in a registry stores artifacts, not secrets. The lab for Key Vault references is in section 2A (`M2-security-and-configuration/2A-key-vault`), *Use Key Vault references in Azure App Service*.

**Health check** pings a path on every instance every minute. A status from 200 to 299 is healthy. An instance that fails 10 pings in a row (you can lower it to 2) is taken out of the load balancer, and an instance that stays unhealthy for an hour is replaced. In the portal: **Monitoring > Health check**, **Enable**, path `/health`, **Save**. In the CLI:

```bash
az webapp config set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --generic-configurations '{"healthCheckPath": "/health"}' --output none
az webapp config show --resource-group "$RESOURCE_GROUP" --name "$APP" --query healthCheckPath --output tsv
```

The second command prints `/health`. Changing the health check restarts the app. There is no default path: you choose it, and it must exist in your app. An app with a single instance is never taken out of rotation, because that would be an outage, so health check does most when the plan runs at least two instances. Add one, and reload `/` a few times: `Answered by` can show two different instance names.

```bash
az appservice plan update --name "$PLAN" --resource-group "$RESOURCE_GROUP" --number-of-workers 2
```

**The log stream** shows what the container writes to the console. The image's `CMD` starts gunicorn with `--access-logfile -`, one line per request. Platform logs (the pull, the start) are on by default; turn on the container's own output, then watch it:

```bash
az webapp log config --name "$APP" --resource-group "$RESOURCE_GROUP" --docker-container-logging filesystem
az webapp log tail --name "$APP" --resource-group "$RESOURCE_GROUP"
```

In a second terminal, `curl "https://$HOST/"` a few times: a log line per request appears. If nothing shows, check again in 30 seconds. Press Ctrl+C to stop. Read back what you switched on:

```bash
az webapp log show --name "$APP" --resource-group "$RESOURCE_GROUP"
```

It prints the logging settings, not log lines. The commands and switches of this part do different jobs:

| Switch or command | What it does |
|---|---|
| `az webapp log config --docker-container-logging filesystem` | collects the container's STDOUT and STDERR: the console output the stream shows |
| `az webapp log config --application-logging` | sets application logging (file system or blob storage): another switch, not the one for the container's console output |
| `az webapp log config --web-server-logging` | sets the web server's own log (file system) |
| `az webapp log show` | prints the logging settings; no log lines |
| `az webapp log download` | downloads old log files as a zip; Microsoft notes it may not work with web apps on Linux |
| `az webapp log tail` | the live stream |

In the portal, turn the container logs on under **Monitoring > App Service logs**, with **Application logging** set to **File System** and then **Save**; the stream is under **Monitoring > Log stream**. If `az webapp log tail` does not work on your plan, the portal's log stream does.

## Clean up

One resource group holds the registry, the plan and the web app. Deleting it removes them all:

```bash
az group delete --name rg-demo-ai200-m1-appsvc --yes --no-wait
```

Then `rm .env`.

**Cost:** an App Service plan is billed for every hour it exists, even when the app is stopped, and each extra instance adds to the bill. The Basic registry is billed per day. Delete the group when you stop.
