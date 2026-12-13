# 1B · Azure Container Registry and ACR Tasks

You create a private registry for container images, push an image to it, control who may push and pull, and then let Azure build the image for you: on demand, on every commit to GitHub, when its base image changes and on a schedule. The example is an automated image build pipeline for the **version page**, a small Flask app (`app.py`) that shows its version, the tag its image was built with, a message, whether a secret is set, and which instance answered.

## Starting state

The only thing you need is the source in this folder (`app.py`, `requirements.txt`, `Dockerfile`, `Dockerfile-base`, `acr-task.yaml`), a signed-in Azure CLI (`az login`), Docker running, and a GitHub account for the last three labs. There is no `setup.sh`: the registry is the thing this section teaches, so you create it in the first lab, in a new resource group. Nothing here depends on another section.

> **On an Azure free account?** Microsoft's docs say: "Azure Container Registry task runs are temporarily paused from Azure
> free credits." The labs from *Build an image in Azure using az acr build* onwards use ACR Tasks, so on free credits they are
> refused. The labs before them (create a registry, push with Docker, tags, roles) work on any subscription.

Run every command from this folder, in one Bash terminal.

## Lectures

| Lecture | Files |
|---|---|
| Create an Azure Container Registry | this README, the first lab below |
| Build and push an image to ACR | `Dockerfile`, `app.py`, `requirements.txt`, `.dockerignore` |
| Image tags, digests and versioning | this README: the commands that show tags and digests |
| ACR roles: who can push and pull | this README |
| ACR Tasks explained | no files: a concept |
| Build an image in Azure using az acr build | `Dockerfile`, `app.py` |
| Run a container in ACR Tasks using az acr run | `acr-task.yaml` |
| Put your code on GitHub | `app.py`, `requirements.txt`, `Dockerfile`, `.dockerignore` |
| Automatically rebuild an image on every commit | `Dockerfile`, your GitHub repository |
| Base image updates and scheduled builds | `Dockerfile`, `Dockerfile-base` |

### Create an Azure Container Registry

A registry is one Azure resource: a name, a place and a price. It holds images; it does not run them. It starts empty.

In the portal: **Create a resource**, then **Container Registry** (the docs path is Create a resource > Infrastructure services > Container Registry), then **Create**. Fill in:

- **Resource group**: **Create new**, `rg-demo-ai200-m1-acr`.
- **Registry name**: unique across Azure, 5 to 50 lowercase letters and digits, no dashes. It becomes part of the registry's address.
- **Location**: East US 2.
- **Pricing plan**: Basic, the cost-optimized plan for learning.
- **Domain name label scope**: Tenant Reuse. The login server gets a hash, `<name>-<hash>.azurecr.io`, so nobody else can take over your old name after you delete the registry. The choice is permanent, so always copy the login server from the portal or the CLI instead of typing it.
- **Role assignment permissions mode**: RBAC Registry Permissions, the mode this section's roles lab uses.

Then **Review + create**, **Create**, **Go to resource**. The Overview shows the **Login server**. Under **Settings > Properties** you can read the mode again.

The same thing in the CLI. The registry name comes from `REGISTRY`; `$RANDOM` makes it unlikely to be taken, and `az acr check-name` says whether it is free:

```bash
RESOURCE_GROUP=rg-demo-ai200-m1-acr
LOCATION=eastus2
REGISTRY="crai200$RANDOM$RANDOM"

az acr check-name --name "$REGISTRY" --dnl-scope TenantReuse
az group create --name "$RESOURCE_GROUP" --location "$LOCATION"
az acr create --resource-group "$RESOURCE_GROUP" --name "$REGISTRY" --sku Basic \
  --dnl-scope TenantReuse --role-assignment-mode rbac
LOGIN_SERVER=$(az acr show --name "$REGISTRY" --query loginServer --output tsv)
echo "$LOGIN_SERVER"
```

`check-name` prints `nameAvailable` as `true` for a free name. The last line prints something like `crai200…-<hash>.azurecr.io`. Note the two names: the **registry name** (`$REGISTRY`) and the **login server** (`$LOGIN_SERVER`). Commands that sign in take the name; Docker commands take the login server.

Keep both for the next terminal (`.env` is never committed; the folder's `.dockerignore` also keeps it out of images):

```bash
printf 'RESOURCE_GROUP=%s\nLOCATION=%s\nREGISTRY=%s\nLOGIN_SERVER=%s\n' \
  "$RESOURCE_GROUP" "$LOCATION" "$REGISTRY" "$LOGIN_SERVER" > .env
# in a new terminal: source .env
```

### Build and push an image to ACR

A push needs three things: a signed-in Docker, an image name that starts with the login server, and the push itself.

```bash
docker build --platform linux/amd64 --build-arg IMAGE_TAG=1.0 --tag version-page:1.0 .
az acr login --name "$REGISTRY"
docker tag version-page:1.0 "$LOGIN_SERVER/version-page:1.0"
docker image ls "$LOGIN_SERVER/version-page"
docker push "$LOGIN_SERVER/version-page:1.0"
```

- `--platform linux/amd64`: Azure Container Apps accepts `linux/amd64` images, and an Apple-silicon Mac builds `arm64` by default. On an Apple-silicon Mac the flag makes Docker emulate, which is slower than a normal build.
- `az acr login --name` takes the registry **name**, never the login server. It prints `Login Succeeded`. It writes a token for Docker that is valid for 3 hours; run it again when a push says you are not signed in. Docker must be running.
- `docker tag` copies nothing: it gives the same image a second name. `docker image ls` shows two names for one image ID.
- `docker push` uploads each layer, then the manifest. Layers the registry already has print `Layer already exists`, and the last line shows the image's **digest**.

The Azure Cloud Shell cannot run this lab: it has no Docker daemon. If the push is refused with a permission error, your identity needs a push role on the registry; the roles lab shows how.

Check what arrived:

```bash
az acr repository list --name "$REGISTRY" --output table
az acr repository show-tags --name "$REGISTRY" --repository version-page --output table
```

`version-page` is a repository, created by the first push, and `1.0` is its tag. In the portal: the registry, **Services > Repositories**.

### Image tags, digests and versioning

A **tag** is a name you choose and can move. A **digest** (`sha256:…`) is the SHA-256 hash of an image's manifest: it always names the same content. Build a second image, give it a moving tag too, and look at both:

```bash
docker build --platform linux/amd64 --build-arg IMAGE_TAG=1.1 --tag "$LOGIN_SERVER/version-page:1.1" .
docker push "$LOGIN_SERVER/version-page:1.1"
docker tag "$LOGIN_SERVER/version-page:1.1" "$LOGIN_SERVER/version-page:stable"
docker push "$LOGIN_SERVER/version-page:stable"
az acr manifest list-metadata --registry "$REGISTRY" --name version-page \
  --query "[].{digest: digest, tags: tags}" --output json
```

The code is the same in both images; only the tag the page shows differs, which is enough to make a second image. The output lists each manifest's digest with the tags that point at it: `1.1` and `stable` share one digest, `1.0` has its own.

Now move `stable` to the older image and list again:

```bash
docker tag "$LOGIN_SERVER/version-page:1.0" "$LOGIN_SERVER/version-page:stable"
docker push "$LOGIN_SERVER/version-page:stable"
az acr manifest list-metadata --registry "$REGISTRY" --name version-page \
  --query "[].{digest: digest, tags: tags}" --output json
```

`stable` now sits on the digest of `1.0`; every digest is unchanged. A tag can point somewhere else tomorrow; a digest never does. Pull the exact image by digest, copying a digest from the listing:

```bash
docker pull "$LOGIN_SERVER/version-page@<digest>"
```

Microsoft's guidance: use **stable tags** (`1.0`, `stable`) for base images, which keep receiving updates, and **unique tags** for deployments, so a restart or a scale-out never pulls something newer than the other instances run. A build ID is a good unique tag; the build labs below use `{{.Run.ID}}`.

### ACR roles: who can push and pull

Owning a registry and being allowed to put images in it are different permissions. In this registry's mode (RBAC Registry Permissions) two roles do the work: **AcrPull** can pull, **AcrPush** can push and pull. Owner and Contributor on the registry also reach the images in this mode, so a pipeline or an app should get the narrow role instead.

Create one identity for a pipeline that pushes and one for an app that only pulls, and give each its role on the registry:

```bash
REGISTRY_ID=$(az acr show --name "$REGISTRY" --query id --output tsv)

az identity create --resource-group "$RESOURCE_GROUP" --name id-version-page-ci
az identity create --resource-group "$RESOURCE_GROUP" --name id-version-page-app
CI_ID=$(az identity show --resource-group "$RESOURCE_GROUP" --name id-version-page-ci --query principalId --output tsv)
APP_ID=$(az identity show --resource-group "$RESOURCE_GROUP" --name id-version-page-app --query principalId --output tsv)

az role assignment create --assignee-object-id "$CI_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPush --scope "$REGISTRY_ID"
az role assignment create --assignee-object-id "$APP_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$REGISTRY_ID"

az role assignment list --assignee "$CI_ID" --scope "$REGISTRY_ID" --output table
az role assignment list --assignee "$APP_ID" --scope "$REGISTRY_ID" --output table
```

The two lists show `AcrPush` for the pipeline's identity and `AcrPull` for the app's. A new role assignment can take a few minutes to take effect. You cannot sign in as a managed identity from your laptop, so the proof of `AcrPull` comes when an app pulls with its identity (the App Service section).

Two more things to look at, both read-only. The registry's **admin user** is a single shared username and password with full access; it is off by default, and it stays off:

```bash
az acr show --name "$REGISTRY" --query "{adminUserEnabled: adminUserEnabled, roleAssignmentMode: roleAssignmentMode}" --output table
```

A **lock** is not a role: it is a flag on the stored image. Lock the release tag, then try to overwrite it with a different image:

```bash
az acr repository update --name "$REGISTRY" --image version-page:1.0 --write-enabled false
az acr repository show --name "$REGISTRY" --image version-page:1.0 --output jsonc
docker build --platform linux/amd64 --build-arg IMAGE_TAG=changed --tag "$LOGIN_SERVER/version-page:1.0" .
docker push "$LOGIN_SERVER/version-page:1.0"
```

`show` lists the image's attributes with write disabled, and the push is refused. Unlock it again:

```bash
az acr repository update --name "$REGISTRY" --image version-page:1.0 --write-enabled true
```

### Build an image in Azure using az acr build

`az acr build` is `docker build` and `docker push` with Azure as the machine. Your computer only uploads the folder: the build context. No Docker is needed locally, and the Dockerfile does not change.

```bash
az acr build --registry "$REGISTRY" --image version-page:2.0 --build-arg IMAGE_TAG=2.0 .
```

The log is the story: your folder is packed and uploaded, a run is queued with a **Run ID**, an agent signs in to your registry and runs your Dockerfile step by step, pushes the image, and ends with `Run ID: … was successful after …`. The `.` at the end is the context, the folder you hand over (`.dockerignore` is honoured). `--registry` takes the registry name; `--image` takes no login server, ACR adds it. By default ACR Tasks builds for Linux and AMD64, so an Apple-silicon Mac needs no `--platform` here.

Tag with the run's own ID so every build gets a name that is never reused, then list the runs:

```bash
az acr build --registry "$REGISTRY" --image "version-page:{{.Run.ID}}" --build-arg IMAGE_TAG=acr-build .
az acr task list-runs --registry "$REGISTRY" --output table
az acr repository show-tags --name "$REGISTRY" --repository version-page --output table
```

Each quick build is a row in the run list, and the tag list now has a tag equal to that Run ID. Run logs are stored for 30 days: `az acr task logs --registry "$REGISTRY"` prints the last run's log.

Notes: anything on the command line, `--build-arg` values included, may be logged by ACR, so never pass a secret that way (`--secret-build-arg` exists for that). On Azure free credits, task runs are paused (see the starting state). If your registry used the ABAC permissions mode, `az acr build` and `az acr run` would need `--source-acr-auth-id [caller]`; this registry does not.

### Run a container in ACR Tasks using az acr run

`az acr build` stops at the registry. `az acr run` goes on: it runs a container, in Azure, from an image in your registry. `$Registry` stands for your registry's login server; the single quotes keep your shell from expanding it. The last words are what the container runs, as in `docker run`, and `/dev/null` means there is no source folder to upload:

```bash
az acr run --registry "$REGISTRY" --cmd '$Registry/version-page:1.0 python --version' /dev/null
```

The log shows the agent signing in to your registry, starting the container, and its output: the Python version inside your image, then `Run ID: … was successful`. Nothing ran on your computer.

A task file can chain steps: `acr-task.yaml` builds the image, pushes it and runs it, using `$Registry` and `$ID` (the run's ID) as variables. This time the folder is uploaded:

```bash
az acr run --registry "$REGISTRY" --file acr-task.yaml .
```

You get a build log, a push, and the container's output, in one run. The new image is tagged with the run's ID, so `az acr repository show-tags --name "$REGISTRY" --repository version-page --output table` shows one more tag.

### Put your code on GitHub

ACR Tasks can only watch code that Azure can reach, so your code needs a home on GitHub. Make a new folder outside this repository and copy the app into it, so your repository holds just the app:

```bash
mkdir ~/version-page
cp app.py requirements.txt Dockerfile .dockerignore ~/version-page/
cd ~/version-page
printf '.venv/\n__pycache__/\n.env\n' > .gitignore
```

On github.com, create a new **public** repository named `version-page`. Do not add a README, a `.gitignore` or a licence: the repository must be empty. Then:

```bash
GIT_USER=<your GitHub user name>
git init -b main
git add .
git commit -m "Version page 1.0"
git remote add origin "https://github.com/$GIT_USER/version-page.git"
git push -u origin main
```

- `git add .` stages the files for the first commit; `.gitignore` keeps `.env` and the virtual environment out of it. Never add passwords or keys to a repository.
- `git init -b main` names the first branch `main`, which is what an empty GitHub repository expects.
- If `git commit` says "Author identity unknown", run `git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"`, then commit again.
- GitHub no longer accepts your account password for Git. The first `git push` signs you in through a browser window (Git Credential Manager), or you run `gh auth login` with the GitHub CLI first, or you paste a personal access token when it asks for a password.

Reload the repository on GitHub: the files are there.

### Automatically rebuild an image on every commit

A **task** is a standing order stored in the registry: build this repository's Dockerfile into this image name. Creating it builds nothing. Its commit trigger rings a webhook on your repository, so every push starts a run.

Use the same terminal as before, or run `source .env` in this section's folder and set `GIT_USER` again. To create that webhook ACR Tasks needs a GitHub personal access token. Create a **classic** token at <https://github.com/settings/tokens/new>: a description such as `ACR Tasks demo`, a short expiry, and for a public repository the scopes `repo:status` and `public_repo`. Keep the token in an environment variable only, typed without echo, never in a file:

```bash
read -rs GIT_PAT
export GIT_PAT
```

Paste the token and press Enter. Then create the task. `{{.Run.ID}}` makes every build's tag unique, and the branch follows `#` in the repository address:

```bash
az acr task create \
  --registry "$REGISTRY" \
  --name version-page-commit \
  --image 'version-page:{{.Run.ID}}' \
  --context "https://github.com/$GIT_USER/version-page.git#main" \
  --file Dockerfile \
  --arg IMAGE_TAG=commit-task \
  --git-access-token "$GIT_PAT"
```

The output shows the task as `Enabled`, with a source trigger for `commit`. Run it once by hand to test, then change the code and push:

```bash
az acr task run --registry "$REGISTRY" --name version-page-commit

cd ~/version-page
# edit app.py: change VERSION = "1.0" to VERSION = "1.1", then
git add app.py
git commit -m "Version 1.1"
git push

az acr task list-runs --registry "$REGISTRY" --output table
az acr task logs --registry "$REGISTRY"
```

A manual run streams its log to your terminal, a commit-triggered run does not: read it with `az acr task logs`. The run list gets a row for the task with its trigger shown, and `az acr repository show-tags` has one more tag, the new Run ID. On GitHub the webhook is under the repository's **Settings > Webhooks**.

Remember the limits: ACR Tasks does not support commit triggers on GitHub Enterprise repositories; a rebuilt image only lands in the registry, nothing redeploys an app that runs the old tag; and the token is on the command line, which Microsoft warns may be logged, so use the narrowest scope, a short expiry, and delete the token when you are done.

### Base image updates and scheduled builds

Your image's base can change while your code does not: a patch to `python`, for example. A task watches the base images it discovers while building, and rebuilds your image when one changes. A base in your own registry triggers a run immediately; a base on Docker Hub is only checked every 10 to 60 minutes, so Microsoft's advice is to keep your base images in your own registry. This lab keeps its base there.

Go back to this section's folder, where `Dockerfile-base` is (not the copy in `~/version-page`). `Dockerfile-base` is a small base of its own. Build it in your registry, under a stable tag:

```bash
az acr build --registry "$REGISTRY" --image base/python:3.13 --file Dockerfile-base .
```

Create a second task from the same repository. Its build argument points `FROM` at that base, and the commit trigger is off so only the base can start it (it needs no token because the repository is public):

```bash
az acr task create \
  --registry "$REGISTRY" \
  --name version-page-base \
  --image 'version-page:{{.Run.ID}}' \
  --arg BASE_IMAGE="$LOGIN_SERVER/base/python:3.13" \
  --arg IMAGE_TAG=base-task \
  --context "https://github.com/$GIT_USER/version-page.git#main" \
  --file Dockerfile \
  --commit-trigger-enabled false
```

Run the task once by hand. A task only learns its base image when it builds, so this first run is required:

```bash
az acr task run --registry "$REGISTRY" --name version-page-base
az acr task list-runs --registry "$REGISTRY" --output table
```

Now patch the base: build it again under the same tag, with a new `BASE_RELEASE`. Then list the runs, again after a minute if no new row has appeared:

```bash
az acr build --registry "$REGISTRY" --image base/python:3.13 --build-arg BASE_RELEASE=2 --file Dockerfile-base .
az acr task list-runs --registry "$REGISTRY" --output table
```

A new run of `version-page-base` appears by itself, and its TRIGGER column says `Image Update`: the base changed and ACR Tasks rebuilt the dependent image. Run the new image in Azure to see the patched base inside it, using the Run ID of that row:

```bash
az acr run --registry "$REGISTRY" --cmd '$Registry/version-page:<run-id> printenv BASE_RELEASE' /dev/null
```

It prints `2`. A new tag on the base does not trigger the task, only a changed image under the tag the Dockerfile uses, which is why base images keep stable tags.

A **timer trigger** starts a task on a schedule: five cron fields (minute, hour, day, month, day of week) in UTC. Add one that fires every five minutes, wait for it, then remove it so nothing keeps building:

```bash
az acr task timer add --registry "$REGISTRY" --name version-page-base \
  --timer-name every-five-minutes --schedule "*/5 * * * *"
az acr task timer list --registry "$REGISTRY" --name version-page-base
az acr task list-runs --registry "$REGISTRY" --output table
az acr task timer remove --registry "$REGISTRY" --name version-page-base --timer-name every-five-minutes
```

After the next five-minute mark the run list gets a row whose TRIGGER is `Timer`. A real schedule might be `"0 3 * * *"` (03:00 UTC every day); `az acr task create --schedule` sets one when the task is created. A scheduled task is also how a registry cleans up old images, for example with `acr purge`.

## Clean up

Everything lives in one resource group. Deleting it removes the registry, its images, the tasks and the two identities:

```bash
az group delete --name rg-demo-ai200-m1-acr --yes --no-wait
```

Also delete the webhook ACR Tasks added to your GitHub repository (**Settings > Webhooks**, if it is still there), revoke the personal access token at <https://github.com/settings/tokens>, and remove the local files: `rm .env`, `docker image prune` for the images you built, and the `~/version-page` folder if you no longer need it.

**Cost:** a registry is billed per day while it exists, even when empty; Basic is the cost-optimized plan this section uses. The resource group is the thing to delete when you stop.
