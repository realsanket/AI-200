# 5A · Azure Container Apps

Azure Container Apps runs containers without a server or a cluster to look after. In this section you deploy a versioned API,
the web app of our made-up online shop SketchCart, from a YAML file, ship a new version as a new revision, give it settings and a secret (one of them kept in
Key Vault), split traffic between two revisions and give testers a label of their own, scale it on HTTP traffic (down to zero and
back), keep one client on one replica with session affinity, run a scheduled job beside it, and troubleshoot it when something is
broken. At the end you scale a second kind of app, a worker with no web page, on the length of a queue with KEDA: that part has
[its own folder, `keda/`](keda/README.md), with its own `setup.sh` and its own resource group. In the web app labs you watch every step on the page itself: it shows the version, the image tag, the message, whether a secret arrived, and
which replica answered.

![What you build in this section: SketchCart's web app as a container app, pulled from your registry with a managed identity, split between an old and a new revision, scaled on HTTP traffic, with a scheduled job beside it](images/what-you-build.png)

## Starting state

This section starts from a registry that already holds the image, because Azure Container Registry and managed identities are
taught in their own sections, earlier in the course. `setup.sh` makes it, off camera:

- a resource group, `rg-demo-ai200-aca`
- a container registry with two images built from [`sketchcart-web/`](sketchcart-web/): `sketchcart-web:1.0` and `sketchcart-web:2.0`
- a user-assigned managed identity with the `AcrPull` role on that registry, so the app can pull without a password
- a key vault with one fake secret, `backend-api-key`, and the `Key Vault Secrets User` role for the same identity, because Key
  Vault is taught in section 2A (the lectures "Create a key vault and store a secret" and "Retrieve Key Vault secrets using Python
  and managed identity"): here you only teach the app to read the secret
- the Container Apps CLI extension and the two resource providers it needs (`Microsoft.App`, `Microsoft.OperationalInsights`)

Both images come from the same folder. In a real project a new version means changed code; here the build argument
`APP_VERSION` stands in for that, so one folder gives you the page as version 1.0 and as version 2.0. The build argument
`IMAGE_TAG` is the tag, shown on the page too.

```bash
az login
./setup.sh
```

`setup.sh` takes an optional resource group and location (`./setup.sh <resource-group> <location>`; the defaults are
`rg-demo-ai200-aca` and `eastus2`) and writes the names the labs use into `.env`. Run `source .env` in every new terminal.
The role assignment can take a few minutes to apply: if the first deployment reports a problem pulling the image, wait a
little and run it again.

## Lectures

| Lecture | What it uses |
|---|---|
| Overview: Azure Container Apps | no files: a concept |
| Container Apps: environments, apps, revisions and replicas | no files: a concept |
| Deploy a private container to Azure Container Apps | [`app.yaml`](app.yaml), README section below (the job at its end runs on the environment it made) |
| Understanding ingress: external, internal, HTTP and TCP | no files: a concept (the `ingress:` block of [`app.yaml`](app.yaml) is where it is set; the optional custom domain steps are in the README section "Add a custom domain") |
| Deploy a new application version | [`app.yaml`](app.yaml) (its `probes` entry), README section below |
| Configure environment variables, secrets and Key Vault references | README section below (the key vault it reads is made by [`setup.sh`](setup.sh)) |
| Understanding single and multiple revision modes | README section below (the way back to single mode is in "Generate HTTP traffic and observe replica scaling") |
| Split traffic between two revisions | [`load.py`](load.py), README section below |
| Understanding HTTP scaling, replicas and scale to zero | no files: a concept |
| Generate HTTP traffic and observe replica scaling | [`load.py`](load.py), README section below |
| Troubleshoot logs, revisions and connectivity | [`sketchcart-web/Dockerfile`](sketchcart-web/Dockerfile) (the request lines of the log), README section below |
| Understanding KEDA and event-driven autoscaling | [`keda/`](keda/README.md) |
| Scale Azure Container Apps using Azure Service Bus queue length | [`keda/`](keda/README.md#scale-azure-container-apps-using-azure-service-bus-queue-length) |
| Scale Azure Container Apps using Azure Storage Queue | [`keda/`](keda/README.md#scale-azure-container-apps-using-azure-storage-queue) |

The last three lectures are event-driven scaling. They do not use this folder's app or its resource group: open
[`keda/`](keda/README.md), run its `setup.sh`, and delete its group, `rg-demo-ai200-keda`, when you are done.

The labs continue from one another: each starts from what the one before it left running. In a new terminal, run `source .env`
and set `FQDN` and `REVISIONS` again (the commands are in the first lab) before you continue.

**Starting later in the section?** `start-at.sh` makes everything the labs before yours make, with the same commands, and writes the
names (`FQDN`, `REVISIONS`, `STABLE`) into `.env`:

| Lab | What it starts from |
|---|---|
| Deploy a private container to Azure Container Apps | `./setup.sh` |
| Deploy a new application version | the app at version 1.0, or `./start-at.sh version` |
| Configure environment variables, secrets and Key Vault references | the app at version 2.0, or `./start-at.sh secrets` |
| Understanding single and multiple revision modes | the app reads its secret from Key Vault, or `./start-at.sh modes` |
| Split traffic between two revisions | multiple revision mode, all traffic on one revision, or `./start-at.sh traffic` |
| Generate HTTP traffic and observe replica scaling | the new revision has all the traffic, or `./start-at.sh scale` |
| Troubleshoot logs, revisions and connectivity | single revision mode, one replica always running, or `./start-at.sh troubleshoot` |

### Deploy a private container to Azure Container Apps

First the environment. It is the boundary around apps (and jobs) that share a network, a Dapr setup and a log destination, and
YAML cannot create it. A resource provider must be registered before the first Container Apps resource, so register the two
providers first. `setup.sh` already did it, so typing it again changes nothing:

```bash
source .env
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait
az containerapp env create --name sketchcart-env --resource-group "$RESOURCE_GROUP" --location "$LOCATION" \
  --enable-workload-profiles
az containerapp env workload-profile list --name sketchcart-env --resource-group "$RESOURCE_GROUP" --output table
```

`--enable-workload-profiles` is on by default (the CLI reference lists `true` as its default), so the flag changes nothing here,
but it is the switch that gives the environment workload profiles: each app picks one and sets its own CPU and memory
(`resources:` in `app.yaml`). Two other switches of this
command do something else: `--enable-mtls` turns on mTLS peer authentication between the apps of the environment, and
`--internal-only` gives the environment an internal load balancer only. `workload-profile list` shows the workload profiles the
environment has.

With no log settings the command also creates a Log Analytics workspace for the environment's logs, a separate billed
service. `az resource list --resource-group "$RESOURCE_GROUP" --output table` shows everything this section has made so far.

The app is one file. Open [`app.yaml`](app.yaml): `properties.configuration` is how the app is wired (the `ingress` and the
`registries` entry), `properties.template` is what runs (the container, its settings, the scale limits). The registry entry
names the managed identity instead of a password. In the container, `resources` is where this one app sets its CPU and memory,
and the `probes` entry tells the platform when a replica may get requests: a readiness probe that asks `/health` on port 8000.
The file has two placeholders, your registry and the identity's resource ID. Fill them into a copy (`app.rendered.yaml`, which
git ignores):

```bash
sed -e "s|<IDENTITY_ID>|$IDENTITY_ID|g" -e "s|<REGISTRY>|$REGISTRY|g" app.yaml > app.rendered.yaml
```

Then deploy it. `--yaml` takes everything about the app from the file; the name, the group and the environment still come from
the command line:

```bash
az containerapp create --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --environment sketchcart-env --yaml app.rendered.yaml
```

The command prints the app as JSON; check that `provisioningState` says it succeeded. The app's address is its fully
qualified domain name, which `ingress` made for you:

```bash
FQDN=$(az containerapp show --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --query properties.configuration.ingress.fqdn --output tsv)
echo "https://$FQDN"
```

Open the address in the browser (in the portal it is **Application Url** on the app's **Overview** page). The page shows version 1.0, image tag 1.0, the message from `app.yaml`, `Secret set: no`, and the host name of the replica that
answered. The portal shows the revision and its replica on **Revisions and replicas**, the identity on **Identity**, and on
**Secrets** that no password is stored. Now look at the ingress settings and the revision the first deployment made from the
terminal. The table query is used again in the next labs:

```bash
az containerapp ingress show --name sketchcart-web --resource-group "$RESOURCE_GROUP"

REVISIONS='[].{name:name, active:properties.active, replicas:properties.replicas, traffic:properties.trafficWeight, health:properties.healthState, running:properties.runningState}'
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
```

`ingress show` prints `external: true` and `targetPort: 8000`: the app is reachable from outside the environment, and traffic
is sent to port 8000 inside the container (the port the Dockerfile's `gunicorn` listens on). The revision list shows one
revision, the first one.

Last, a job in the same environment. An app is meant to stay available and serves requests; a job is a container that runs a task for a
finite time and then stops. SketchCart's web app never ends, so the job uses Microsoft's public sample image, which waits a few
seconds, prints a message and stops. The schedule is the trigger type `Schedule` and a cron expression: `*/2 * * * *` is every
two minutes, and cron expressions in a job are evaluated in UTC:

```bash
az containerapp job create --name sketchcart-job --resource-group "$RESOURCE_GROUP" \
  --environment sketchcart-env --trigger-type Schedule --cron-expression "*/2 * * * *" \
  --replica-timeout 1800 --replica-retry-limit 0 --parallelism 1 --replica-completion-count 1 \
  --image mcr.microsoft.com/k8se/quickstart-jobs:latest --cpu 0.25 --memory 0.5Gi
```

Wait a few minutes, then list the job's executions (in the portal: the job's **Execution history**). The scheduled runs appear
with their status:

```bash
az containerapp job execution list --name sketchcart-job --resource-group "$RESOURCE_GROUP" --output table
```

Now start it by hand:

```bash
az containerapp job start --name sketchcart-job --resource-group "$RESOURCE_GROUP"
az containerapp job execution list --name sketchcart-job --resource-group "$RESOURCE_GROUP" --output table
```

`job start` runs the job once, now, whatever its trigger type is. It does not set a recurrence: the schedule comes from the
trigger type and the cron expression you gave `job create`. Look back at the order you typed: register the provider, create the
environment, create the job. The environment has to exist before a job can be created in it. Delete the job now, so it stops
running every two minutes:

```bash
az containerapp job delete --name sketchcart-job --resource-group "$RESOURCE_GROUP" --yes
```

### Add a custom domain

This part is optional: it needs a domain you own, so no other lab depends on it. A custom domain with HTTPS takes five steps, in
this order:

1. **Enable ingress.** It is already on: `app.yaml` has `external: true`, and a managed certificate also needs HTTP ingress that
   is open to the internet.
2. **Add the DNS records** at your domain provider. For a subdomain such as `app.<your-domain>`, a CNAME record points it at the
   app's own address, and a TXT record, `asuid.app`, holds the domain verification code. The two values:

   ```bash
   az containerapp show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "properties.configuration.ingress.fqdn" --output tsv
   az containerapp show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "properties.customDomainVerificationId" --output tsv
   ```

   (An apex domain uses an A record to the environment's IP address instead, and `asuid` as the TXT host.)
3. **Add the domain** to the app:

   ```bash
   az containerapp hostname add --hostname app.<your-domain> --name sketchcart-web --resource-group "$RESOURCE_GROUP"
   ```

4. **Validate the domain.** Container Apps checks the DNS records to see that you own the domain. In the portal this is the
   **Validate** button. In the CLI the check happens in the next command, with `--validation-method` (`CNAME` for a subdomain).
5. **Bind the certificate**, the last step: HTTPS works only after it. In the portal this is the **Add** button. The CLI command
   binds a free managed certificate, and it takes several minutes:

   ```bash
   az containerapp hostname bind --hostname app.<your-domain> --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
     --environment sketchcart-env --validation-method CNAME
   ```

The page `https://app.<your-domain>` then answers like the app's own address. To bring your own certificate instead of a managed
one, `az containerapp env certificate upload` uploads it to the environment first. In the portal, steps 3 to 5 are on the app's
**Custom domains** page.

### Deploy a new application version

Image `sketchcart-web:2.0` is already in the registry. Pointing the app at it changes the template, and a change to the template
makes a new revision, named by its suffix.

In the portal: the app's **Revisions and replicas** page > **Create new revision**, enter the name suffix `v2`, select the
container, change its image tag to `2.0`, **Save**, then **Create**. (If the portal warns that the registry's admin user is
off, leave it off and type the tag.)

The command is the other way to do the same. Choose one of the two: the suffix `v2` can be used only once.

```bash
az containerapp update --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --image "$REGISTRY.azurecr.io/sketchcart-web:2.0" --revision-suffix v2
```

In single revision mode, the default, the platform starts the new revision beside the old one; the old revision keeps the
traffic until the new one is ready, then the traffic moves and the old revision is deactivated. On **Revisions and replicas**,
the new revision is on the **Active revisions** tab and the first one moves to **Inactive revisions**. From the terminal, the
plain list shows only active revisions, so after the switch you see one row; `--all` adds the inactive ones:

```bash
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table --all
```

Open the address in the browser: the page now says version 2.0 and image tag 2.0.

`app.yaml` still says `1.0` and `v1` after this: in your own project, change the tag and the suffix in the file and deploy it
with `az containerapp update --yaml`.

The new revision also has the readiness probe from `app.yaml`, because an update changes only what it names:

```bash
az containerapp show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "properties.template.containers[0].probes"
```

The list includes the `Readiness` probe (in the portal: **Containers**, the **Health probes** tab). In single revision mode the
traffic moves to the new revision only when the new revision has as many replicas as the old one (within its own limits) and
all of them pass their startup and readiness probes. That is what the probe is for: a **readiness** probe says whether a replica may get requests, a
**liveness** probe restarts a container that is stuck, a **startup** probe checks that the application has started, which helps a
slow start, and a TCP probe only checks that a port answers, where an HTTP probe asks the application itself. A probe does not
keep a replica alive or warm: the minimum replica count does that, and the scaling lab below uses it.

### Configure environment variables, secrets and Key Vault references

A secret belongs to the app, not to a revision. Setting one does not create a revision. A container reads it through an
environment variable whose value starts with `secretref:` and names the secret. The environment variables are part of the
template, so setting them does create a revision.

In the portal: **Secrets** > **Add**, name `demo-secret`, type **Container Apps Secret**, value `made-up-value`. Then
**Revisions and replicas** > **Create new revision**, suffix `v3`, select the container, and under **Environment variables** set
`APP_MESSAGE` to `Hello from a setting I changed` and add `APP_SECRET` with the source **Reference a secret**, `demo-secret`.
**Save**, then **Create**.

The commands are the other way to do the same. Choose one of the two: the suffixes `v3` here and `v3kv` below can be used only
once.

```bash
az containerapp secret set --name sketchcart-web --resource-group "$RESOURCE_GROUP" --secrets demo-secret=made-up-value
az containerapp secret list --name sketchcart-web --resource-group "$RESOURCE_GROUP"
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table

az containerapp update --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APP_MESSAGE="Hello from a setting I changed" APP_SECRET=secretref:demo-secret \
  --revision-suffix v3

az containerapp show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "properties.template.containers[0].env"
```

`secret list` prints the secret's name and no value (adding `--show-values` would print it). Setting the secret did not make a
new revision: only the change of the environment variables did. `env` lists `APP_MESSAGE` with its `value` and `APP_SECRET`
with a `secretRef`, never the secret itself. Open the page in the browser: it shows the new message and `Secret set: yes`; it
never shows the secret's value. Anyone who may list the secrets can read `demo-secret`, and the built-in role Container Apps
Operator may.

`demo-secret` is stored inside the app's environment: it is a Container Apps secret. When the key has to live outside the app's
environment, the place is Key Vault, and what it holds is a **secret** (a Key Vault *key* is for signing and encryption, not for an
API key). `setup.sh` already made the vault, a fake API key in it named `backend-api-key`, and gave the app's managed identity the
`Key Vault Secrets User` role, the role that reads secret values (section 2A teaches the vault and the role). Here you teach the
app's side: a Container Apps secret that is a *reference* to the Key Vault secret, which the app reads with its managed identity
(`identityref:`):

In the portal: open the key vault, **Secrets** > `backend-api-key` > its current version, and copy the **Secret Identifier**.
Then in the app, **Secrets** > **Add**, name `backend-api-key`, type **Key Vault reference**, paste the address, remove the
version and the slash before it, and select the identity `id-sketchcart-pull`. Then **Create new revision**, suffix `v3kv`, and
change the source of `APP_SECRET` to the secret `backend-api-key`. **Save**, then **Create**.

Or with the commands:

```bash
source .env
az containerapp secret set --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --secrets "backend-api-key=keyvaultref:$SECRET_URI,identityref:$IDENTITY_ID"
az containerapp secret list --name sketchcart-web --resource-group "$RESOURCE_GROUP"

az containerapp update --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APP_SECRET=secretref:backend-api-key --revision-suffix v3kv
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
```

If `secret set` reports an authentication problem, the role assignment of `setup.sh` has not applied yet: wait a few minutes and run
it again. `secret list` shows the name and no value. The revision list shows a new revision, `v3kv`: the `secretref` in the
template changed, the same as before. The page says `Secret set: yes`. It said yes before too. To see where the value comes
from, open **Containers** > **Environment variables** (`APP_SECRET` refers to `backend-api-key`) and **Secrets**
(`backend-api-key` refers to the vault). No second credential was stored anywhere: Container
Apps read the vault with the app's identity. The address has no version at the end, so the app uses the latest version of the secret and
picks up a newer one within 30 minutes (a revision that uses it in an environment variable restarts by itself to read it); put a
version at the end of the address to keep a fixed one.

Two choices decide this setup. Where the key lives: a Key Vault *secret*, not a Key Vault key, and not a
Container Apps secret, which lives inside the app's environment. How the app gets in: a *managed identity*, which has no credential
for anyone to keep; a service principal needs a secret or a certificate that someone has to renew, and workload identity is how
pods of a Kubernetes cluster (AKS) get an identity, not how a container app does.

A running revision does not pick up a *changed* secret value by itself: restart it with
`az containerapp revision restart --name sketchcart-web --resource-group "$RESOURCE_GROUP" --revision <revision-name>`, or make
a new revision.

### Understanding single and multiple revision modes

So far the app has been in single revision mode: a new revision takes all the traffic once it is ready, and the old one is
switched off. In multiple revision mode, revisions stay active side by side, and the traffic weights say who gets the requests.

In the portal: **Revisions and replicas**, choose the revision mode **Multiple**, **Apply**. Or with the command:

```bash
az containerapp revision set-mode --name sketchcart-web --resource-group "$RESOURCE_GROUP" --mode multiple
```

Changing the mode does not create a revision, and it does not activate the old ones. Now look at the traffic rule:

```bash
az containerapp ingress traffic show --name sketchcart-web --resource-group "$RESOURCE_GROUP"
```

It says `latestRevision: true`: whichever revision is newest gets all the requests, so the next release would still move
everybody at once. Put the name of the live revision on the rule instead:

```bash
STABLE=$(az containerapp show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query properties.latestRevisionName --output tsv)
az containerapp ingress traffic set --name sketchcart-web --resource-group "$RESOURCE_GROUP" --revision-weight "$STABLE=100"
az containerapp ingress traffic show --name sketchcart-web --resource-group "$RESOURCE_GROUP"
```

The weight now stands next to the revision's name. The page looks as before, and a new revision would get no requests until you
change the rule. Leave the app like this for the next lab.

### Split traffic between two revisions

You start in multiple revision mode, with all the traffic on one revision by name. Before you create the new revision, keep the
name of the live one:

```bash
STABLE=$(az containerapp show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query properties.latestRevisionName --output tsv)
```

Now make a second revision: the same image with a different message, so the page tells them apart. In the portal: **Revisions
and replicas** > **Create new revision**, suffix `v4`, select the container, set `APP_MESSAGE` to
`Hello from the new revision`, **Save**, then **Create**.

The command is the other way to do the same. Choose one of the two: the suffix `v4` can be used only once.

```bash
az containerapp update --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APP_MESSAGE="Hello from the new revision" --revision-suffix v4
```

Then, whichever way you chose:

```bash
NEW=$(az containerapp show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query properties.latestRevisionName --output tsv)
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
az containerapp ingress traffic show --name sketchcart-web --resource-group "$RESOURCE_GROUP"
```

Both revisions are active, and `STABLE` still carries all the traffic. The new revision runs, and no customer reaches it.

**A label for testers.** A label is a name for one revision, with a URL of its own. Testers call that URL whatever the weights are,
so they try the new revision while production stays on the old one. In the portal: on **Revisions and replicas**, type `test`
in the label column of the new revision and save. Or with the command:

```bash
az containerapp revision label add --name sketchcart-web --resource-group "$RESOURCE_GROUP" --label test --revision "$NEW"
```

Then select the new revision on **Revisions and replicas**: the label's URL is in its details. Open both addresses in the
browser. The label's URL answers with the new revision's message. The app's own address answers with the old revision's, which
has all the traffic. When the next candidate arrives, move the label to it: the URL does not change, so the testers keep one
address. Weights share the app's own address between revisions; a label's address goes to one revision, and the two work
independently.

**A share of real requests.** Now send 20% to the new one (the weights must add up to 100). In the portal, type 80 and 20 into
the traffic column of **Revisions and replicas** and save. Or with the command:

```bash
az containerapp ingress traffic set --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --revision-weight "$STABLE=80" "$NEW=20"
```

Count what answers. `load.py` sends requests from several workers at once; `--count Message` counts the page's message line.
If `$FQDN` is not set in your terminal, paste the address of your app from the browser instead:

```bash
python load.py "https://$FQDN" --seconds 10 --count Message
```

The output has one line per message with its number of requests, and a total. The split is a share of requests, and each
request is assigned at random, so the numbers come out close to 80:20 and never exactly. Run it once and read the real
numbers: running it again until it looks right would prove nothing.

That is a canary: a small share of real requests tries the new revision while the old one, which never stopped, serves the rest.
Traffic splitting is the setting that gives a percentage. Restarting a revision or adding replicas changes capacity, not which
revision gets the requests.

Raise the share in a second step, watch, and go back if the new revision looks worse. Going back is one command (or two numbers
in the portal), because the old revision is still running. With a lowest number of 0 it may have no copy left, and the first
request then waits for one:

```bash
az containerapp ingress traffic set --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --revision-weight "$STABLE=50" "$NEW=50"
python load.py "https://$FQDN" --seconds 10 --count Message

# if the new revision turned out worse (say, errors went up), this puts all the traffic back on the old one
az containerapp ingress traffic set --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --revision-weight "$STABLE=100"
python load.py "https://$FQDN" --seconds 10 --count Message
```

The last run counts only the old message: every request is back on the old revision. That is the rollback: a weight moved, and
nothing to restart. (Nothing was wrong with the new revision in this lab, so the next steps use it.)

When you are happy with the new revision, send it everything. `latest` always means the newest revision, so later updates in
the next labs take the traffic once they are ready. Then deactivate the old one, but only after you are sure: until then
it is the quick way back, and an active revision scales on its own and uses resources even when it gets no traffic. In the
portal you deactivate it on **Revisions and replicas**.

```bash
az containerapp ingress traffic set --name sketchcart-web --resource-group "$RESOURCE_GROUP" --revision-weight latest=100
az containerapp revision deactivate --name sketchcart-web --resource-group "$RESOURCE_GROUP" --revision "$STABLE"
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table --all
```

### Generate HTTP traffic and observe replica scaling

A scale rule is part of the template, so adding one makes a new revision. This one is an HTTP rule: add a replica when the
number of concurrent requests goes above 1, up to 5 replicas, and none at all when nobody is asking. (`app.yaml` set 0 to 3
replicas and no rule, so the default HTTP rule applied until now, with 10 requests for each replica.) The small threshold makes
a small load enough. Microsoft Learn defines "concurrent requests" here as the requests of the last 15 seconds divided by 15,
so it is a rate, not a count of requests in flight.

In the portal: the app's **Scale** page > **Edit and deploy**, suffix `v5`, and on the scale tab set the replicas to 0 and 5,
add an HTTP rule named `http-load` with 1 concurrent request, and create the revision.

The command is the other way to do the same. Choose one of the two: the suffixes `v5` here and `v6` below can be used only once.

```bash
az containerapp update --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --min-replicas 0 --max-replicas 5 \
  --scale-rule-name http-load --scale-rule-http-concurrency 1 \
  --revision-suffix v5

az containerapp replica list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "[].name" --output tsv
```

With nobody asking the replica list can be empty. Send 90 seconds of load:

```bash
python load.py "https://$FQDN" --seconds 90 --workers 10
```

Watch the count while it runs: in the portal, the list of replicas on **Revisions and replicas** (select **Refresh** now and
then), or in a second terminal:

```bash
source .env
for i in 1 2 3 4 5 6; do
  az containerapp replica list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "length(@)" --output tsv
  sleep 15
done
```

The replica count climbs while the load runs, and `load.py` ends with one line per replica that answered: compare those host
names with the ones `az containerapp replica list --query "[].name"` prints. Replica numbers are a target, not a promise, so
a count one above or below what you expect is not an error.

Now stop sending requests and keep looking at the replica count, without opening the page. Scaling in takes a while: the scale
behavior table in Microsoft Learn lists a 300-second scale-down stabilization window and a 300-second cool-down before the last
replica goes, so expect several minutes before the list is empty, and read the clock rather than a promise. With zero replicas
nothing is billed for the app. The next request starts a replica again, and that first answer is slower (a cold start):

```bash
time curl -s -o /dev/null "https://$FQDN"
```

Run the same line again: it is quick now, because a replica is already there. So the wait came from starting it, not from your
network.

To keep one replica ready for the first request, set a minimum. The readiness probe says when a replica may get requests; the
minimum says whether a replica exists at all, so an app that must always be available needs both. The scale limits are part of the
template, so this makes a new revision. In the portal: **Scale** > **Edit and deploy**, suffix `v6`, minimum replicas 1. Or:

```bash
az containerapp update --name sketchcart-web --resource-group "$RESOURCE_GROUP" --min-replicas 1 --revision-suffix v6
```

Wait until the app has been quiet for as long as before, and don't open the page. Right after the release, the answer would also
be quick with a minimum of 0. Then:

```bash
time curl -s -o /dev/null "https://$FQDN"
```

The answer is quick this time, because one replica kept running. The probe could not do that: it checks a replica, and it does not
start one or keep one. A replica that stays running is billed while it runs, so the zero from before is the cheaper setting for an
app that can wait for a cold start.

**Session affinity** keeps one client on one replica: the ingress sets a cookie and sends the requests that carry it to the same
replica. It works with HTTP ingress, which this app has, and only in single revision mode: TCP has no cookies, and multiple
revision mode is not supported. You switched to multiple mode earlier, so go back first: in the portal, **Revisions and
replicas**, revision mode **Single**, **Apply**, or with the command (changing the mode does not create a revision):

```bash
az containerapp revision set-mode --name sketchcart-web --resource-group "$RESOURCE_GROUP" --mode single
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table --all
```

The list shows what the switch did to the revisions. There must be several replicas to see affinity work, so send load for a
minute:

```bash
python load.py "https://$FQDN" --seconds 60 --workers 10
```

When it ends, the replicas stay for a few minutes. Open the page in the browser and refresh it about ten times: `Answered by`
changes. Now turn affinity on. In the portal: the app's **Ingress** page, set **Session affinity** to **Enabled** and select
**Save**. Or:

```bash
az containerapp ingress sticky-sessions set --name sketchcart-web --resource-group "$RESOURCE_GROUP" --affinity sticky
az containerapp ingress sticky-sessions show --name sketchcart-web --resource-group "$RESOURCE_GROUP"
```

Refresh the page about ten times again. After the first answer, which brings the cookie, the name stays the same, unless that
replica goes away, because a client can be sent to a new replica when its old one is no longer available. Then run `load.py`
for a short time: it keeps no cookies, so several replicas still answer.

```bash
python load.py "https://$FQDN" --seconds 10
```

Turn affinity off again (in the portal, on **Ingress**, or with the command):

```bash
az containerapp ingress sticky-sessions set --name sketchcart-web --resource-group "$RESOURCE_GROUP" --affinity none
```

Leave session affinity off unless the app needs it: without it, the ingress spreads requests more evenly across replicas.

### Troubleshoot logs, revisions and connectivity

Ask the same three questions in this order: which revision is serving and is it healthy (the revision list), what the platform
says about it (the system log), and what the app says about itself (the console log). `az containerapp logs show` reads one
revision, replica and container at a time, the latest revision by default; name another with `--revision` or `--replica`.
In the portal, under Monitoring, **Log stream** shows the **Console** and the **System** log, and **Console** is a shell in a
replica; the target port is on the app's **Ingress** page.

**Watch the log as it happens.** Log streaming shows the console output while it is written. The Dockerfile starts `gunicorn` with
`--access-logfile -`, so the app writes one line per request to its console. In the portal: **Log stream**, **Console**. Or in
a terminal:

```bash
az containerapp logs show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --type console --follow --tail 20
```

Open the page in the browser and refresh it a few times. The request lines arrive as the requests are made (lines with
`/health` are the readiness probe); stop the stream in the terminal with Ctrl+C. `--tail` is how many earlier lines it shows
first. If the app has several replicas, the stream follows one of them: name it with `--replica`
(`az containerapp replica list` lists them).

**A revision that cannot start.** Point the app at a tag that does not exist:

```bash
az containerapp update --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --image "$REGISTRY.azurecr.io/sketchcart-web:9.9" --revision-suffix broken

az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table --all
az containerapp logs show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --type system
```

Read what the update command prints: it is normally refused, because Container Apps checks a new image first. Then there is no
revision called `broken`. If the revision does appear, the system log names the image. Either way, the app's own log says
nothing about it, because the new version never started. In the registry, under **Repositories**, `sketchcart-web` has no tag
`9.9`. Open the page in the browser: it keeps answering with the version that was live before, because traffic only moves to a
revision once it is ready. That is how single revision mode works, the mode you switched back to in the last lab. Fix it with
the right tag and a suffix that was not used before (a revision suffix can be used only once):

```bash
az containerapp update --name sketchcart-web --resource-group "$RESOURCE_GROUP" \
  --image "$REGISTRY.azurecr.io/sketchcart-web:2.0" --revision-suffix fixed
```

**A setting that is wrong.** Now break the connection instead: tell the ingress to send traffic to a port nothing listens on.
Ingress belongs to the whole app, so this does not create a revision. In the portal, change **Target port** to 9000 on the app's
**Ingress** page and save. Or:

```bash
az containerapp ingress update --name sketchcart-web --resource-group "$RESOURCE_GROUP" --target-port 9000
```

Open the page in the browser: after a few seconds it is not served any more. The system log may warn that the target port does
not match the listening port, but do not wait for it. Look at the revision list, then ask the app where it listens, and compare
that with the ingress:

```bash
az containerapp revision list --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
az containerapp logs show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --tail 300
az containerapp ingress show --name sketchcart-web --resource-group "$RESOURCE_GROUP" --query "{external:external, targetPort:targetPort}"
```

The console log is the app's own output: gunicorn prints `Listening at: http://0.0.0.0:8000` when it starts, while the ingress
says 9000. (`--tail 300` reaches back to the start-up lines, because the log also fills with one line per request, and you may see
`GET /health` lines from the readiness probe among them. If the replica has run for a long time, the start-up line is out of
reach: the last line of the Dockerfile shows the port.) Open the page a few times and read the console log again: the
`GET /health` lines still arrive, your own `GET /` lines do not, so the requests are lost before the app. The readiness probe of
`app.yaml` asks port 8000 directly, where the app does answer, so the revision can keep looking healthy while the page is
down. Its health may also change after some minutes, because Container Apps can add default probes that check the target port.
Ask the app from the inside instead, with the container console, which is a shell in a running replica (in the portal:
**Console** under Monitoring). Exit it with Ctrl-D:

```bash
az containerapp exec --name sketchcart-web --resource-group "$RESOURCE_GROUP" --command sh
```

```bash
python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read().decode())"
```

The second command runs inside the replica, and the app answers on port 8000 from there: the app is fine, and the ingress says
the wrong port. Run the same line with `9000` in place of `8000` and you get `Connection refused`: that is what the ingress
gets.

The two tools are different: log streaming is output you read as it is written, and the console is a shell you type into. The other
places to look are for other questions: Log Analytics keeps logs for queries over time (the monitoring module comes back to it),
and metrics are numbers, such as CPU and requests. Neither is a live console. Put the port back, on the **Ingress** page or with
the command, then open the page in the browser: it returns.

```bash
az containerapp ingress update --name sketchcart-web --resource-group "$RESOURCE_GROUP" --target-port 8000
```

## Clean up

```bash
az group delete --name rg-demo-ai200-aca --yes --no-wait
```

This deletes this folder's group only. The KEDA labs have a group of their own, `rg-demo-ai200-keda` ([`keda/`](keda/README.md#clean-up)).

**Coming back later?** `./setup.sh` makes the starting state again, and `./start-at.sh` followed by `version`, `secrets`, `modes`,
`traffic`, `scale` or `troubleshoot` also makes what the labs before yours make (the table above).

Then delete `.env` and `app.rendered.yaml`: they name resources that no longer exist. A deleted key vault
is kept in a soft-deleted state and holds its name for the retention period; the name here is random, so this does not get in
the way.

Cost: a container app is billed for the resources its replicas use while they run, and not at zero replicas. The registry costs
money per day while it exists, and the environment's Log Analytics workspace is billed as its own service, so delete the group
when you are done rather than leaving the section standing.
