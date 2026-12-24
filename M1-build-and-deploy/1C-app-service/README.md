# 1C · Containers on Azure App Service

You host the container on Azure App Service: a plan and a web app that run the private image from your registry, pull it with a managed identity instead of a password, take a new version, are configured with app settings, watched by a health check, and read through their logs. The example is the web app of our made-up online shop SketchCart, the same `app.py` as in [Azure Container Registry](../1B-container-registry/):

![What you build in this section: an App Service web app that pulls SketchCart's image from your registry with the managed identity id-sketchcart-app, with its plan, its page and its log stream](images/what-you-build.png)

| Address | Answers |
|---|---|
| `/` | the version, the image tag, the message (`APP_MESSAGE`), whether a secret is set (`APP_SECRET`, its value is never shown), and which instance answered |
| `/health` | `{"status": "ok"}`, what a health check calls |

## Starting state

This section starts from what Azure Container Registry's section leaves in `rg-demo-ai200-m1-acr`: a registry with `sketchcart-web:1.0` and `1.1`, and the user-assigned identity `id-sketchcart-app` with `AcrPull` on that registry.

`setup.sh` is the same command whether you come from that section, skip ahead, or come back after deleting everything. It takes your registry when it still exists, makes only what is missing, and writes `.env` in this folder (no secret in it). It creates no App Service resource: the labs do. On Azure free credits, have Docker running: Azure pauses cloud builds there, so `setup.sh` builds a missing image with Docker on your machine.

```bash
az login
./setup.sh
source .env
```

`./setup.sh [resource-group] [location]` takes another group and location (default `eastus2`) if you want them. Run every command from this folder, in one Bash terminal; in a new terminal, run `source .env` again.

**Starting later in the section?** `start-at.sh` makes everything the earlier labs make:

```bash
./start-at.sh version     # the web app runs image 1.0
./start-at.sh settings    # the web app runs image 1.1
source .env
```

## What each lab starts from

| Lab | What it starts from |
|---|---|
| Deploy a private container using managed identity | `./setup.sh` |
| Deploy a new container image version to App Service | the web app of the lab before, or `./start-at.sh version` |
| Configure environment variables and application secrets | the web app running image 1.1, or `./start-at.sh settings` |
| Configure and verify App Service health checks | the same. After `./start-at.sh settings` the page still says `Message: not set`: that script does not set the message or the secret, and this lab does not need them |
| View container logs and troubleshoot startup failures | the same. `./start-at.sh settings` does not turn on the health check either, so you see no `/health` lines in the log |

## Lectures

| Lecture | Files |
|---|---|
| Overview: Containers on Azure App Service | no files |
| Azure App Service: the web app and its plan | no files: a concept |
| Deploy a private container using managed identity | `setup.sh`, `Dockerfile`, `app.py`, `requirements.txt` |
| Deploy a new container image version to App Service | this README |
| Configure environment variables and application secrets | `app.py`, this README |
| Configure and verify App Service health checks | `app.py` (`/health`), this README |
| View container logs and troubleshoot startup failures | this README: the log switches table |

### Deploy a private container using managed identity

An **App Service plan** is the machine you pay for: its operating system, its size, its price. A **web app** is your app running on a plan. The image is private, so the web app must prove who it is before the registry lets it pull. It does that with the identity you already made, `id-sketchcart-app`, and its `AcrPull` role: Azure looks after the identity's credentials, so no password is typed or stored anywhere.

In the portal: **Create a resource**, **Web App**. Choose the resource group `rg-demo-ai200-m1-acr`, a name (it becomes part of the address, so it must be free), **Publish**: Container, **Operating System**: Linux, the registry's region, and a new Linux plan, `plan-sketchcart`, on **Basic B1**. On the **Container** tab:

- turn **Sidecar support** off (this section uses the classic single-container setup; with sidecar support on, the `WEBSITES_PORT` setting below has no effect);
- choose **Azure Container Registry** and your registry;
- **Authentication**: **Managed identity**, and the identity `id-sketchcart-app`;
- image `sketchcart-web`, tag `1.0`.

**Review + create**, **Create**, **Go to resource**. You never turn on the registry's admin user, and there is no password.

The same in the CLI (do one or the other, not both):

```bash
source .env
PLAN=plan-sketchcart
APP="sketchcart-web-$RANDOM$RANDOM"
printf 'PLAN=%s\nAPP=%s\n' "$PLAN" "$APP" >> .env

az appservice plan create --name "$PLAN" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" \
  --is-linux --sku B1

IDENTITY_ID=$(az identity show --resource-group "$RESOURCE_GROUP" --name id-sketchcart-app --query id --output tsv)

az webapp create --resource-group "$RESOURCE_GROUP" --plan "$PLAN" --name "$APP" \
  --container-image-name "$LOGIN_SERVER/sketchcart-web:1.0" \
  --assign-identity "$IDENTITY_ID" \
  --acr-use-identity --acr-identity "$IDENTITY_ID" \
  --output none
```

- `--container-image-name` is the whole address of the image: registry, name and tag.
- `--assign-identity` attaches the identity to the web app.
- `--acr-use-identity` says: pull with a managed identity. `--acr-identity` says which one. Both take the identity's resource ID, kept in `IDENTITY_ID`.

If you made the plan and the app in the portal, save their names for the next commands: open `.env` in VS Code and add the two lines `PLAN=<your plan>` and `APP=<your app>`, or run `printf 'PLAN=%s\nAPP=%s\n' <your plan> <your app> >> .env`. Then `source .env`.

App Service also has to know which port the container listens on. It can find ports 80 and 8080 by itself; for any other port Microsoft tells you to set `WEBSITES_PORT`, and our app listens on 8000. In our own test App Service found 8000 too, but the docs do not promise that, so tell it. In the portal: **Settings > Environment variables**, **Add** `WEBSITES_PORT` with the value `8000`, **Apply**. In the CLI:

```bash
az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" --settings WEBSITES_PORT=8000 --output none
HOST=$(az webapp show --resource-group "$RESOURCE_GROUP" --name "$APP" --query defaultHostName --output tsv)
echo "HOST=$HOST" >> .env
echo "https://$HOST"
```

Open that address in the browser (in the portal it is **Default domain** on the Overview page). The first start has to pull the image, so give it a few minutes and reload. The page shows `SketchCart`, `Version: 1.0`, `Image tag: 1.0`, `Message: not set`, `Secret set: no` and `Answered by`. Add `/health` to the address: `{"status":"ok"}`. A plan costs money for every hour it exists, even when the app is stopped.

`WEBSITES_PORT` is an **app setting**, the first of several you set in this section. App Service hands app settings to the container as environment variables. `WEBSITES_PORT` is the exception: App Service reads it itself, to know which port to send requests to, and does not pass it into the container.

Check that the pull really uses the identity and that nothing else could:

```bash
az webapp config show --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --query "[linuxFxVersion, acrUseManagedIdentityCreds]" --output tsv
az webapp config appsettings list --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --query "[?starts_with(name, 'DOCKER_REGISTRY_SERVER')].name" --output tsv
az acr show --name "$REGISTRY" --query adminUserEnabled --output tsv
az acr config authentication-as-arm show --registry "$REGISTRY"
```

The first prints the image and `True`. The second lists names only: there is no user name setting and no password setting. The third prints `false`: the admin user is off. The last shows that the registry accepts Microsoft Entra (ARM audience) tokens, which is the default: managed identity pulls fail with an `UNAUTHORIZED` "token validation failed" error without it. If it is disabled, `az acr config authentication-as-arm update --registry "$REGISTRY" --status enabled` turns it on.

A new role assignment can take a few minutes to reach the pull. If the first start fails, wait and try again. The role depends on the registry's permission mode: this registry uses classic RBAC, so it is `AcrPull`; on a registry with ABAC repository permissions it is `Container Registry Repository Reader`.

This app uses a **user-assigned** identity: a separate resource that you create once and attach to one or more apps. A **system-assigned** identity is the other kind: a switch on the app, deleted with the app.

Four ways would not meet "no stored credentials": the registry's admin user, a registry password in the app settings, credentials written into the Dockerfile (they end up in the image and in source control), and an ACR webhook (it sends a notice after a push and authenticates nobody). An identity with a role assignment is the one that stores nothing.

### Deploy a new container image version to App Service

The registry already holds `sketchcart-web:1.1`, pushed in *Image versions, digests and tag locking* (`setup.sh` makes it if you skipped that). The web app still runs `1.0`: a new tag in the registry changes nothing until you point the app at it.

Check first that the tag is in the registry. Then in the portal: the web app, **Deployment Center**, set **Tag** to `1.1`, **Save**. If the portal suggests the sidecar setup, do not accept it: `WEBSITES_PORT` has no effect there. Leave **Continuous deployment** off: it reacts to a new push of the tag that is selected, not to a new tag. In the CLI:

```bash
az webapp config container set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --container-image-name "$LOGIN_SERVER/sketchcart-web:1.1" --output none
```

The app restarts and pulls the new image with its identity. Give it a few minutes and reload: `Image tag: 1.1`. `Version: 1.0` stays, because the code did not change; only the image tag the build was given did.

**Go back once.** The same step with the older tag is your way back when a new version is wrong: choose `1.0`, **Save**, and check the page (in the CLI, the same command with `:1.0`). Then set `1.1` again and leave the app on it: the next labs start from there.

### Configure environment variables and application secrets

**App settings** reach the app as environment variables when it starts, so one image runs everywhere with different settings. `app.py` reads two of them, `APP_MESSAGE` and `APP_SECRET`. Any change to a setting restarts the app.

In the portal: **Settings > Environment variables**, **Add** `APP_MESSAGE` with the value `Hello from App Service`, **Add** `APP_SECRET` with the value `made-up-value`. Select **Apply** in the panel after each one, then **Apply** on the page and **Confirm**: only then are they saved. Write the names exactly as in `app.py`, because Azure does not check them. In the CLI, the secret is read without echo, so it never appears on screen or in your shell history:

```bash
az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --settings APP_MESSAGE="Hello from App Service" --output none
read -rs APP_SECRET_VALUE
az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --settings APP_SECRET="$APP_SECRET_VALUE" --output none
unset APP_SECRET_VALUE
```

Newer versions of the Azure CLI hide the values in the output of `appsettings set`, and `--output none` keeps the output empty in every version. `read -rs` keeps the secret out of your shell history, but the command still receives it as an argument, so this is a way to keep a lab tidy and not a way to manage real secrets. After the restart, reload the page: it shows your message and `Secret set: yes`, and `Image tag` is still `1.1`. The image did not change; only its settings did.

The portal hides setting values by default, but anyone who can edit the app can show them (select **Show value** in the row of `APP_SECRET` to see yours), and `az webapp config appsettings list` prints values in plain text. List names only:

```bash
az webapp config appsettings list --resource-group "$RESOURCE_GROUP" --name "$APP" --query "[].name" --output tsv
```

Settings are encrypted when stored. In this lab the made-up secret sits in the setting itself, to keep the lab small. A real secret belongs in **Key Vault**, with a **Key Vault reference** in the setting: the setting holds `@Microsoft.KeyVault(SecretUri=https://<vault>.vault.azure.net/secrets/<name>)`, the web app's managed identity reads the vault (with the role `Key Vault Secrets User`), and the app still reads a normal environment variable. The other places are wrong ones: a Dockerfile `ENV` line is stored in the image, where anyone who can pull the image can read it; a GitHub secret belongs to GitHub Actions, not to the running app; and a Helm chart package in a registry stores artifacts, not secrets. The lab for Key Vault references is in [`M2-security-and-configuration/2A-key-vault`](../../M2-security-and-configuration/2A-key-vault/), *Use Key Vault references in Azure App Service*.

### Configure and verify App Service health checks

A process can be running and still not answer. **Health check** asks a path on every instance every minute. A status from 200 to 299 is healthy. An instance that fails 10 checks in a row (you can lower it to 2) is taken out of the load balancer, and an instance that stays unhealthy for an hour is replaced. There is no default path: you choose it, and it must exist in your app. Ours is `/health`; open it in the browser first. Then try `/healthy`: it answers Not Found, status 404. That is what App Service would see if you gave it a path that does not exist.

In the portal: **Monitoring > Health check**, **Enable**, path `/health`, **Save**. Then open the **Instances** tab: your instance should become Healthy after a few minutes. If it does not, although the page opens, check the path. In the CLI:

```bash
az webapp config set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --generic-configurations '{"healthCheckPath": "/health"}' --output none
az webapp config show --resource-group "$RESOURCE_GROUP" --name "$APP" --query healthCheckPath --output tsv
```

The second command prints `/health`. Changing the health check restarts the app. An app with a single instance is never taken out of rotation, because that would be an outage, but after an hour of failed checks it can still be replaced. When all instances of an app fail, none is taken out either. So health check does most when the plan runs at least two instances. Optional, and it costs more while it runs: add one, reload `/` a few times (`Answered by` can show two different instance names), then go back to one:

```bash
az appservice plan update --name "$PLAN" --resource-group "$RESOURCE_GROUP" --number-of-workers 2
az appservice plan update --name "$PLAN" --resource-group "$RESOURCE_GROUP" --number-of-workers 1
```

Two app settings change how health check reacts. This lab keeps the defaults:

| App setting | Default | What it does |
|---|---|---|
| `WEBSITE_HEALTHCHECK_MAXPINGFAILURES` | 10 | failed checks in a row before an instance counts as unhealthy (2 to 10) |
| `WEBSITE_HEALTHCHECK_MAXUNHEALTHYWORKERPERCENT` | 50 | the largest share of the instances, in percent, that is taken out of the load balancer at once |

### View container logs and troubleshoot startup failures

**The log stream** shows what happens to the container. Platform logs (the pull, the start) are on by default; the container's own console output you switch on. In the portal: **Monitoring > App Service logs**, set **Application logging** to **File System**, **Save**; then **Monitoring > Log stream**. In the CLI:

```bash
az webapp log config --name "$APP" --resource-group "$RESOURCE_GROUP" --docker-container-logging filesystem
az webapp log tail --name "$APP" --resource-group "$RESOURCE_GROUP"
```

If nothing shows, check again in 30 seconds. Press Ctrl+C to stop watching; the app keeps running.

The image's Gunicorn command does not log requests. Turn that on with one more app setting, without building a new image: `GUNICORN_CMD_ARGS` with the value `--access-logfile -` (the dash means the console). Add it under **Settings > Environment variables**, or:

```bash
az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --settings "GUNICORN_CMD_ARGS=--access-logfile -" --output none
```

After the restart, watch the stream again and reload the page: there is a line for each request. You may also see `/health` (the health check) and, near the start, `/robots933456.txt` with a 404: App Service sends that one to see whether the container answers, and Microsoft says to ignore it.

**Break the start on purpose, and read why.** Point the app at a tag that does not exist, `9.9`: **Deployment Center**, **Tag**, **Save**, or:

```bash
az webapp config container set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --container-image-name "$LOGIN_SERVER/sketchcart-web:9.9" --output none
```

Watch the log stream: look for the lines about pulling the image. If you come too late, open **Deployment Center > Logs**. Then look at the tags in the registry: there is no `9.9`. The page may keep answering from the old container for a while, or return an error: the log, not the page, says what went wrong. Put it right by setting the tag back to `1.1`, then check that the page answers:

```bash
az webapp config container set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --container-image-name "$LOGIN_SERVER/sketchcart-web:1.1" --output none
```

When a start fails, ask in this order. Was the image pulled (registry address, tag, the identity and its role)? Did the process in the container start? Does it listen on the port App Service sends requests to (`WEBSITES_PORT`)?

Gunicorn writes `Listening at` before it loads the code, so read the lines after it too. An error there and `Worker failed to boot` mean that the image itself is wrong: run the same image with `docker run` on your computer to see the same error.

The commands and switches of this part do different jobs:

| Switch or command | What it does |
|---|---|
| `az webapp log config --docker-container-logging filesystem` | collects the container's STDOUT and STDERR: the console output the stream shows |
| `az webapp log config --application-logging` | sets application logging (file system or blob storage): another switch, not the one for the container's console output. The portal's **Application logging** sets the switch above for a container, not this one |
| `az webapp log config --web-server-logging` | sets the web server's own log (file system) |
| `az webapp log show` | prints the logging settings; no log lines |
| `az webapp log download` | downloads old log files as a zip; Microsoft notes it may not work with web apps on Linux |
| `az webapp log tail` | the live stream |

If `az webapp log tail` does not work on your plan, the portal's log stream does.

## Stop for today, or finish

The plan is billed for every hour it exists, even when the app is stopped, and each extra instance adds to the bill. The Basic registry is billed per day.

| You | Do this | What it costs |
|---|---|---|
| **Go on now** to ACR Tasks | keep everything | the plan and the registry |
| **Stop for a while** | delete the web app and its plan, keep the registry | the registry, billed per day |
| **Stop for long**, or finished | delete the resource group | nothing |

**Stop for a while.** Stopping the web app is not enough: delete it and its plan.

```bash
source .env
az webapp delete --resource-group "$RESOURCE_GROUP" --name "$APP" --keep-empty-plan
az appservice plan delete --resource-group "$RESOURCE_GROUP" --name "$PLAN" --yes
```

To come back: `./start-at.sh settings` makes the web app again, running image 1.1. It does not set `APP_MESSAGE`, `APP_SECRET` or the health check: run those labs again if you want them. (To go straight to *Deploy an automatically built image to Azure App Service*, `./start-at.sh webapp` in `../1D-acr-tasks` makes the app with all three.)

**Stop for long, or finish.** This deletes the registry, its images, the identity, the plan and the app, and cannot be undone. Look through **Resource groups > rg-demo-ai200-m1-acr** first, then:

```bash
az group delete --name rg-demo-ai200-m1-acr --yes --no-wait
rm -f .env ../1B-container-registry/.env
```

To come back: `./setup.sh` makes the group, the registry, both images and the identity again, then `./start-at.sh version` or `settings` the web app.
