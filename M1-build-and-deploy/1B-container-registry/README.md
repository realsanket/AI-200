# 1B · Azure Container Registry

You create a private registry for container images, push an image to it, tell tags from digests, and give the app an identity that may pull from it and nothing more. The image is `sketchcart-web`, the small Flask app (`app.py`) of our made-up online shop SketchCart. Its page shows its version, the tag its image was built with, a message, whether a secret is set, and which instance answered. The registry you make here is used again in [App Service](../1C-app-service/), which runs the image, and in [ACR Tasks](../1D-acr-tasks/), which lets Azure build it.

![What you build in this section: a registry that holds SketchCart's images, pushed and pulled with Docker, and a managed identity that may only pull them](images/what-you-build.png)

## Starting state

The only thing you need is the source in this folder (`app.py`, `requirements.txt`, `Dockerfile`, `.dockerignore`), a signed-in Azure CLI (`az login`) and Docker running. The registry is the thing this section teaches, so you create it yourself in the first lab, in a new resource group, `rg-demo-ai200-m1-acr`. Nothing here depends on an earlier section.

**Starting later in the section, or coming back after you deleted it?** The labs from *Image versions, digests and tag locking* on need a registry that holds `sketchcart-web:1.0`, the result of the first two labs. `setup.sh` makes exactly that and writes `.env`. It uses a registry that is still there and makes only what is missing:

```bash
az login
./setup.sh
source .env
```

`./setup.sh [resource-group] [location]` takes another group and location (default `eastus2`) if you want them. ACR Tasks builds the image in Azure; where task runs are refused (they are paused on Azure free credits), the script builds with Docker and pushes. Every lab of this section works on any subscription.

Run every command from this folder, in one Bash terminal.

## What each lab starts from

| Lab | What it starts from |
|---|---|
| Create our first Azure Container Registry | nothing |
| Build, tag, push and pull our SketchCart image | the empty registry of the first lab |
| Image versions, digests and tag locking | the registry with `sketchcart-web:1.0` (the first two labs, or `./setup.sh`) |
| Configure ACR permissions using RBAC | the registry (the first lab, or `./setup.sh`) |

## Lectures

| Lecture | Files |
|---|---|
| Overview: Azure Container Registry | no files |
| Understanding Azure Container Registry | no files: a concept |
| Create our first Azure Container Registry | this README |
| Build, tag, push and pull our SketchCart image | `Dockerfile`, `app.py`, `requirements.txt`, `.dockerignore` |
| Image versions, digests and tag locking | this README: the commands that show tags and digests |
| Microsoft Entra ID, managed identities and ACR permissions | this README: who, which role, on what |
| Configure ACR permissions using RBAC | this README |

### Create our first Azure Container Registry

A registry is one Azure resource: a name, a place and a price. It holds images; it does not run them. It starts empty.

In the portal: **Create a resource**, then **Container Registry** (the docs path is Create a resource > Infrastructure services > Container Registry), then **Create**. Fill in:

- **Resource group**: **Create new**, `rg-demo-ai200-m1-acr`.
- **Registry name**: unique across Azure, 5 to 50 lowercase letters and digits, no dashes. It becomes part of the registry's address.
- **Location**: East US 2.
- **Pricing plan**: Basic, the cost-optimized plan for learning.
- **Domain name label scope**: Tenant Reuse. The login server gets a hash, `<name>-<hash>.azurecr.io`, so nobody else can take over your old name after you delete the registry. The choice is permanent, so always copy the login server from the portal or the CLI instead of typing it.
- **Role assignment permissions mode**: RBAC Registry Permissions, the mode *Configure ACR permissions using RBAC* uses.

Then **Review + create**, **Create**, **Go to resource**. The Overview shows the **Login server**. Under **Settings > Properties** you can read the mode again. The registry's **admin user** is off by default: under **Settings > Access keys**, the **Admin user** box is unchecked, and it stays that way through this section. Under **Services > Repositories** the list is empty.

Keep the two names for the next labs. In this folder, make a file named `.env` with two lines, and copy the login server from the Overview (no spaces around `=`):

```text
REGISTRY=<your registry's name>
LOGIN_SERVER=<your login server>
```

Then load it, and check one of the values. Every later lab starts with the same `source .env`:

```bash
source .env
echo "$LOGIN_SERVER"
```

`.env` holds no password. It is never committed, and the folder's `.dockerignore` keeps it out of images.

The same registry with the CLI instead (do one or the other, not both). The registry name comes from `REGISTRY`; `$RANDOM` makes it unlikely to be taken, and `az acr check-name` says whether it is free:

```bash
RESOURCE_GROUP=rg-demo-ai200-m1-acr
LOCATION=eastus2
REGISTRY="sketchcart$RANDOM$RANDOM"

az acr check-name --name "$REGISTRY" --dnl-scope TenantReuse
az group create --name "$RESOURCE_GROUP" --location "$LOCATION"
az acr create --resource-group "$RESOURCE_GROUP" --name "$REGISTRY" --sku Basic \
  --dnl-scope TenantReuse --role-assignment-mode rbac
LOGIN_SERVER=$(az acr show --name "$REGISTRY" --query loginServer --output tsv)
echo "$LOGIN_SERVER"
```

`check-name` prints `nameAvailable` as `true` for a free name. The last line prints something like `sketchcart…-<hash>.azurecr.io`. Note the two names: the **registry name** (`$REGISTRY`) and the **login server** (`$LOGIN_SERVER`). Commands that sign in take the name; Docker commands take the login server.

This writes the same `.env`:

```bash
printf 'REGISTRY=%s\nLOGIN_SERVER=%s\n' "$REGISTRY" "$LOGIN_SERVER" > .env
```

### Build, tag, push and pull our SketchCart image

A push needs three things: a signed-in Docker, an image name that starts with the login server, and the push itself. A push to production also has three needs of its own, and this lab meets each one: a **unique tag**, a **secure sign-in**, and the image **stored in the registry**.

```bash
source .env
docker build \
  --platform linux/amd64 \
  --build-arg IMAGE_TAG=1.0 \
  --tag sketchcart-web:1.0 \
  .
az acr login --name "$REGISTRY"
docker tag \
  sketchcart-web:1.0 \
  "$LOGIN_SERVER/sketchcart-web:1.0"
docker image ls
docker push "$LOGIN_SERVER/sketchcart-web:1.0"
```

- `docker build`: `--build-arg IMAGE_TAG=1.0` hands the Dockerfile a value the page will show, `--tag sketchcart-web:1.0` names the image, and the `.` at the end is this folder, the build context.
- `--platform linux/amd64`: the image will run on Azure, and App Service and Container Apps expect `linux/amd64` images, while an Apple-silicon Mac builds `arm64` by default. There the flag makes Docker emulate, which is slower than a normal build.
- `az acr login --name` takes the registry **name**, never the login server. It prints `Login Succeeded`. It writes a token for Docker that is valid for 3 hours; run it again when a push says you are not signed in. Docker must be running.
- `docker tag` copies nothing: it gives the same image a second name. `docker image ls` shows two names for one image ID.
- `docker push` uploads each layer, then the manifest. Layers the registry already has print `Layer already exists`, and the last line shows the image's **digest**.

The Azure Cloud Shell cannot run this lab: it has no Docker daemon. If the push is refused with a permission error, your identity needs a push role on the registry; see *Configure ACR permissions using RBAC*.

Check what arrived. In the portal: the registry, **Services > Repositories**, **Refresh**. `sketchcart-web` is there, a repository created by the first push, and inside it the tag `1.0`. With the CLI:

```bash
az acr repository list --name "$REGISTRY" --output table
az acr repository show-tags --name "$REGISTRY" --repository sketchcart-web --output table
```

`1.0` is a release name you chose, and you may reuse it: a **stable tag**. A **unique tag** is never reused: every build gets its own, so a deployment always knows which build it runs. Microsoft lists a date-time stamp, a Git commit and a build ID as ways to make one. Here you type one yourself, `1.0-build2`, as a build pipeline would number its second build. Build a second image with that tag, push it and list the tags:

```bash
docker build \
  --platform linux/amd64 \
  --build-arg IMAGE_TAG=1.0-build2 \
  --tag "$LOGIN_SERVER/sketchcart-web:1.0-build2" \
  .
docker push "$LOGIN_SERVER/sketchcart-web:1.0-build2"
az acr repository show-tags --name "$REGISTRY" --repository sketchcart-web --output table
```

The tag list now holds `1.0` and `1.0-build2`, in the portal too. Use unique tags for deployments.

Now pull. Remove the local copies first, so that the image can only come from the registry, then bring one back and run it:

```bash
docker image rm \
  sketchcart-web:1.0 \
  "$LOGIN_SERVER/sketchcart-web:1.0" \
  "$LOGIN_SERVER/sketchcart-web:1.0-build2"
docker image ls "$LOGIN_SERVER/sketchcart-web"
docker pull \
  --platform linux/amd64 \
  "$LOGIN_SERVER/sketchcart-web:1.0-build2"
docker run --rm \
  --publish 8000:8000 \
  "$LOGIN_SERVER/sketchcart-web:1.0-build2"
```

- `docker image rm` removes the images from this computer only; both tags are still in the registry.
- `--platform linux/amd64` on the pull: the registry holds only that version. On an Apple-silicon Mac the pull fails without it (`no matching manifest`).

Open <http://localhost:8000>: the page says `Image tag: 1.0-build2`. Stop the container with Control C.

Now check who you were when you pushed. In the portal, **Settings > Access keys**: **Admin user** is still disabled. With the CLI:

```bash
az acr show --name "$REGISTRY" --query adminUserEnabled
```

`az acr show` reads the registry's settings, and `--query adminUserEnabled` prints only that one. `az acr login` signs Docker in with your **Microsoft Entra ID** identity, the one `az login` used: no registry user name or password anywhere. The command above prints `false`: the admin user is off, and the push worked anyway. The right to push comes from a role on the registry (`AcrPush`; see *Configure ACR permissions using RBAC*). In a pipeline the same sign-in runs as a service principal or a managed identity. Where there is no Docker daemon, `az acr login --name "$REGISTRY" --expose-token` returns a token instead of signing Docker in.

### Image versions, digests and tag locking

A **tag** is a name you choose and can move. A **digest** (`sha256:…`) is the SHA-256 hash of an image's manifest: it always names the same content. Build a second version from the same code; only the tag the page shows differs, which is enough to make a different image:

```bash
source .env
az acr login --name "$REGISTRY"
docker pull --platform linux/amd64 "$LOGIN_SERVER/sketchcart-web:1.0"
docker build \
  --platform linux/amd64 \
  --build-arg IMAGE_TAG=1.1 \
  --tag "$LOGIN_SERVER/sketchcart-web:1.1" \
  .
docker push "$LOGIN_SERVER/sketchcart-web:1.1"
```

Customers use `1.0` today, so give it a second tag, `production`:

```bash
docker tag \
  "$LOGIN_SERVER/sketchcart-web:1.0" \
  "$LOGIN_SERVER/sketchcart-web:production"
docker push "$LOGIN_SERVER/sketchcart-web:production"
```

In the portal, open **Repositories > `sketchcart-web`** and read the digest of each tag: `production` and `1.0` show the same one, `1.1` has its own. With the CLI:

```bash
az acr repository show-tags --name "$REGISTRY" --repository sketchcart-web --detail --query "[].{Tag:name, Digest:digest}" --output table
```

> **Does `production` show a different digest than `1.0`?** This can happen with an older Docker version. With Docker 28.0.4, the push printed `Not all multiplatform-content is present and only the available single-platform image was pushed`, and `production` got its own digest. With Docker 29.10.2, both tags show the same digest. Check yours with `docker --version`, update Docker Desktop, then run the pull, tag and push again.

A production deployment must run the same build even if tags are changed later, and a tag cannot promise that. Copy the digest of `1.0`, from `sha256:` to its end, and keep it in a variable:

```bash
PINNED=<the digest you copied>
echo "$PINNED"
```

Now release `1.1`: the `production` tag moves to the new image, and the `1.0` image does not change.

```bash
docker tag \
  "$LOGIN_SERVER/sketchcart-web:1.1" \
  "$LOGIN_SERVER/sketchcart-web:production"
docker push "$LOGIN_SERVER/sketchcart-web:production"
```

Refresh the portal: `production` now has the digest of `1.1`, and the digest of `1.0` has not changed. Only the name moved.

Run both, one by tag and one by digest. Pull them first, so that both come from the registry:

```bash
docker pull --platform linux/amd64 "$LOGIN_SERVER/sketchcart-web:production"
docker pull --platform linux/amd64 "$LOGIN_SERVER/sketchcart-web@$PINNED"
docker run --rm --detach \
  --name by-tag \
  --publish 8000:8000 \
  "$LOGIN_SERVER/sketchcart-web:production"
docker run --rm --detach \
  --name by-digest \
  --publish 8001:8000 \
  "$LOGIN_SERVER/sketchcart-web@$PINNED"
```

- A colon asks for a tag; `@` asks for a digest.
- `--detach` runs the container in the background, `--name` names it, and `--rm` removes it when it stops.
- `--publish 8000:8000` connects port 8000 of your machine to port 8000 in the container. The second container gets port 8001.

Open <http://localhost:8000> and <http://localhost:8001> in the browser (if a page does not load yet, wait a few seconds and reload). The run by tag says `Image tag: 1.1`, the run by digest says `Image tag: 1.0`. Then stop both:

```bash
docker stop by-tag by-digest
```

The images are `linux/amd64`, so on an Apple-silicon Mac Docker may warn about the platform and run them under emulation, more slowly. Nothing else should be listening on ports 8000 and 8001.

A `production` tag, `latest` and a nightly rebuild all fail the same test: none of them names one build. `latest` changes when a new image is pushed. A rebuild is a new image with a new digest. Only the digest (`image@sha256:...`) names the content.

Microsoft's guidance: use **stable tags** (such as `python:3.13-slim`) for base images, which keep receiving updates, and **unique tags** for deployments, so a restart or a scale-out never pulls something newer than the other instances run. A build ID is a good unique tag; the build labs in [ACR Tasks](../1D-acr-tasks/) use `{{.Run.ID}}`. A deployed image has two guards: deploy it by digest, and lock its tag.

A **lock** is not a role: it is a flag on the stored image. Lock the release tag, then try to overwrite it with a different image:

```bash
az acr repository update \
  --name "$REGISTRY" \
  --image sketchcart-web:1.0 \
  --write-enabled false
az acr repository show \
  --name "$REGISTRY" \
  --image sketchcart-web:1.0
docker build \
  --platform linux/amd64 \
  --build-arg IMAGE_TAG=changed \
  --tag "$LOGIN_SERVER/sketchcart-web:1.0" \
  .
docker push "$LOGIN_SERVER/sketchcart-web:1.0"
```

`--write-enabled false` stops anyone overwriting this image. `show` lists the image's attributes with write disabled, and the push is refused. In the portal the digest of `1.0` is still the one in `PINNED`. (**Settings > Locks** in the portal is something else: it protects the registry as an Azure resource, not a tag.) Unlock it again:

```bash
az acr repository update \
  --name "$REGISTRY" \
  --image sketchcart-web:1.0 \
  --write-enabled true
```

Do not push after unlocking: your local `1.0` is now the changed image, and the registry still holds the original. Bring the original back to this machine:

```bash
docker pull --platform linux/amd64 "$LOGIN_SERVER/sketchcart-web:1.0"
```

### Microsoft Entra ID, managed identities and ACR permissions

Every request to the registry answers three questions:

| Question | What answers it | For SketchCart |
|---|---|---|
| Who is asking? (**authentication**) | an identity in **Microsoft Entra ID** | you, a build pipeline, the running app |
| What may it do? (**authorization**) | a **role**, a named set of permissions | `AcrPush` or `AcrPull` |
| On which resource? | the **scope** | this registry, not the whole subscription |

An identity, a role and a scope together are a **role assignment**. A person signs in with their own account. Software running in Azure gets a **managed identity**: Azure looks after its credentials, so there is no password to store or to leak. Give each identity the smallest role that covers its job (**least privilege**). The registry's **admin user** is one shared username with full access to push and pull; nobody can tell who used it, so it stays off.

Owning a registry and being allowed to put images in it are different permissions. In this registry's mode (RBAC Registry Permissions) two roles do the work: **AcrPull** can pull, **AcrPush** can push and pull. Owner and Contributor on the registry also reach the images in this mode, so a pipeline or an app should get the narrow role instead.

There are two permission modes, and each has its own role names. A registry created with *RBAC Registry + ABAC Repository Permissions* (`az acr create ... --role-assignment-mode rbac-abac`) uses `Container Registry Repository Reader` (pull), `Container Registry Repository Writer` (push, pull and update tags) and `Container Registry Repository Contributor` (also delete). Those roles can be limited to named repositories. Read the registry's mode first (**Settings > Properties** in the portal, or `roleAssignmentMode` in the CLI, below), then pick the role names. Do not switch this lab registry to ABAC: `az acr build` and `az acr run` would then need `--source-acr-auth-id [caller]`.

### Configure ACR permissions using RBAC

The app that will run SketchCart only has to pull its image. So it gets an identity of its own, `id-sketchcart-app`, with one role on the registry: **AcrPull**. The web app uses it in *Deploy a private container using managed identity*, in the next section. First read the mode in the portal, under **Settings > Properties**: RBAC Registry Permissions, so the role is `AcrPull`.

In the portal: search for **Managed Identities**, **Create**, resource group `rg-demo-ai200-m1-acr`, region East US 2, name `id-sketchcart-app`, then **Review + create** and **Create**. Then open the registry, **Access control (IAM)**, **Add**, **Add role assignment**: pick the role `AcrPull`, **Next**, **Assign access to: Managed identity**, **Select members**, **User-assigned managed identity**, `id-sketchcart-app`, **Select**, **Review + assign**. The **Role assignments** tab shows it, with the scope "This resource"; the entries that say "(Inherited)" come from the resource group or the subscription.

The same in the CLI. First get the two IDs: the registry's, and the identity's:

```bash
source .env
RESOURCE_GROUP=rg-demo-ai200-m1-acr
az acr show --name "$REGISTRY" --query id
az identity create --resource-group "$RESOURCE_GROUP" --name id-sketchcart-app
```

The first command prints the registry's ID. `az identity create` prints the new identity, with its `principalId`. Copy the two values:

```bash
REGISTRY_ID=<the registry's ID>
APP_ID=<principalId of id-sketchcart-app>
```

Then give the identity its role. `--assignee-object-id` says who (with `--assignee-principal-type ServicePrincipal`, the kind of identity), `--role` says which role, and `--scope` says on what:

```bash
az role assignment create --assignee-object-id "$APP_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$REGISTRY_ID"

az role assignment list --assignee "$APP_ID" --scope "$REGISTRY_ID" --output table
```

The list shows `AcrPull` for the app's identity. A new role assignment can take a few minutes to take effect. You cannot sign in as a managed identity from your laptop, so the proof of `AcrPull` comes when the web app pulls with it.

A build pipeline of your own, one that pushes images, would get `AcrPush` the same way. SketchCart does not need one: you push with your own sign-in, and ACR Tasks builds and pushes inside the registry.

Two more things to look at, both read-only. The registry's **admin user** is a single shared username and password with full access; it is off by default, and it stays off:

```bash
az acr show --name "$REGISTRY" --query adminUserEnabled
az acr show --name "$REGISTRY" --query roleAssignmentMode
```

The first prints `false`. The second prints `LegacyRegistryPermissions`, the CLI's name for RBAC Registry Permissions.

## Stop for today, or finish

| You | Do this | What it costs |
|---|---|---|
| **Go on now** to App Service | keep everything | the Basic registry, billed per day |
| **Stop for a while** | keep everything: nothing here is billed by the hour | the Basic registry, billed per day |
| **Stop for long**, or finished | delete the resource group | nothing |

To delete everything (the registry, its images and the identity; it cannot be undone), look through the list in the portal under **Resource groups > rg-demo-ai200-m1-acr** first, then:

```bash
az group delete --name rg-demo-ai200-m1-acr --yes --no-wait
rm .env
```

`docker image prune` removes unused images from your computer.

**To come back:** `./setup.sh` makes the group, the registry and `sketchcart-web:1.0` again. `../1C-app-service/setup.sh` adds what the next section starts from: `sketchcart-web:1.1` and `id-sketchcart-app` with `AcrPull`. The tags `1.0-build2` and `production` come back only if you run the commands of their labs again; no later lab needs them.
