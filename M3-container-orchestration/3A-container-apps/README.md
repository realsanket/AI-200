# 3A · Azure Container Apps

Azure Container Apps runs containers without a server or a cluster to look after. In this section you deploy a versioned API,
the version page, from a YAML file, ship a new version as a new revision, give it settings and a secret, split traffic between
two revisions, scale it on HTTP traffic (down to zero and back), and troubleshoot it when something is broken. You watch every
step on the page itself: it shows the version, the image tag, the message, whether a secret arrived, and which replica answered.

## Starting state

This section starts from a registry that already holds the image, because Azure Container Registry and managed identities are
taught in their own sections. `setup.sh` makes it, off camera:

- a resource group, `rg-demo-ai200-m3-aca`
- a container registry with two images built from [`version-page/`](version-page/): `version-page:1.0` and `version-page:2.0`
- a user-assigned managed identity with the `AcrPull` role on that registry, so the app can pull without a password
- the Container Apps CLI extension and the two resource providers it needs (`Microsoft.App`, `Microsoft.OperationalInsights`)

Both images come from the same folder. In a real project a new version means changed code; here the build argument
`APP_VERSION` stands in for that, so one folder gives you the page as version 1.0 and as version 2.0. The build argument
`IMAGE_TAG` is the tag, shown on the page too.

```bash
az login
./setup.sh
```

`setup.sh` takes an optional resource group and location (`./setup.sh <resource-group> <location>`; the defaults are
`rg-demo-ai200-m3-aca` and `eastus2`) and writes the names the labs use into `.env`. Run `source .env` in every new terminal.
The role assignment can take a few minutes to apply: if the first deployment reports a problem pulling the image, wait a
little and run it again.

## Lectures

| Lecture | What it uses |
|---|---|
| Container Apps: environment, app, revision and replica | no files: a concept |
| Deploy a private container to Azure Container Apps | [`app.yaml`](app.yaml), README section below |
| Ingress: external, internal, HTTP and TCP | no files: a concept (the `ingress:` block of [`app.yaml`](app.yaml) is where it is set) |
| Deploy a new application version | README section below |
| Configure environment variables and secrets | README section below |
| Single and multiple revision modes | no files: a concept (the command that switches the mode is typed in the next lab) |
| Split traffic between two revisions | [`load.py`](load.py), README section below |
| Scaling rules, KEDA and scale to zero | no files: a concept |
| Generate HTTP traffic and observe replicas | [`load.py`](load.py), README section below |
| Troubleshoot logs, revisions and connectivity | README section below |

The labs continue from one another: each starts from what the one before it left running. In a new terminal, run `source .env`
and set `FQDN` again (the command is in the first lab) before you continue.

### Deploy a private container to Azure Container Apps

First the environment. It is the boundary around apps that share a network and a log destination, and YAML cannot create it:

```bash
source .env
az containerapp env create --name version-page-env --resource-group "$RESOURCE_GROUP" --location "$LOCATION"
```

With no log settings the command also creates a Log Analytics workspace for the environment's logs, a separate billed
service. `az resource list --resource-group "$RESOURCE_GROUP" --output table` shows everything this section has made so far.

The app is one file. Open [`app.yaml`](app.yaml): `properties.configuration` is how the app is wired (the `ingress` and the
`registries` entry), `properties.template` is what runs (the container, its settings, the scale limits). The registry entry
names the managed identity instead of a password. The file has two placeholders, your registry and the identity's resource ID.
Fill them into a copy (`app.rendered.yaml`, which git ignores):

```bash
sed -e "s|<IDENTITY_ID>|$IDENTITY_ID|g" -e "s|<REGISTRY>|$REGISTRY|g" app.yaml > app.rendered.yaml
```

Then deploy it. `--yaml` takes everything about the app from the file; the name, the group and the environment still come from
the command line:

```bash
az containerapp create --name version-page --resource-group "$RESOURCE_GROUP" \
  --environment version-page-env --yaml app.rendered.yaml
```

The command prints the app as JSON; check that `provisioningState` says it succeeded. The app's address is its fully
qualified domain name, which `ingress` made for you:

```bash
FQDN=$(az containerapp show --name version-page --resource-group "$RESOURCE_GROUP" \
  --query properties.configuration.ingress.fqdn --output tsv)
echo "https://$FQDN"
curl -s "https://$FQDN"
```

The page shows version 1.0, image tag 1.0, the message from `app.yaml`, `Secret set: no`, and the host name of the replica that
answered. Look at the ingress settings and the revision the first deployment made. The table query is used again in the next
labs:

```bash
az containerapp ingress show --name version-page --resource-group "$RESOURCE_GROUP"

REVISIONS='[].{name:name, active:properties.active, replicas:properties.replicas, traffic:properties.trafficWeight, health:properties.healthState, running:properties.runningState}'
az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
```

`ingress show` prints `external: true` and `targetPort: 8000`: the app is reachable from outside the environment, and traffic
is sent to port 8000 inside the container (the port the Dockerfile's `gunicorn` listens on). The revision list shows one
revision, the first one.

### Deploy a new application version

Image `version-page:2.0` is already in the registry. Pointing the app at it changes the template, and a change to the template
makes a new revision. `--revision-suffix` names it:

```bash
az containerapp update --name version-page --resource-group "$RESOURCE_GROUP" \
  --image "$REGISTRY.azurecr.io/version-page:2.0" --revision-suffix v2

az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table --all
curl -s "https://$FQDN"
```

In single revision mode, the default, the platform starts the new revision beside the old one; the old revision keeps the
traffic until the new one is ready, then the traffic moves and the old revision is deactivated. The plain list shows only
active revisions, so after the switch you see one row; `--all` adds the inactive ones, so the first revision is still there.
The page now says version 2.0 and image tag 2.0.

### Configure environment variables and secrets

A secret belongs to the app, not to a revision. Setting one does not create a revision. A container reads it through an
environment variable whose value starts with `secretref:` and names the secret. The environment variables are part of the
template, so setting them does create a revision:

```bash
az containerapp secret set --name version-page --resource-group "$RESOURCE_GROUP" --secrets demo-secret=made-up-value
az containerapp secret list --name version-page --resource-group "$RESOURCE_GROUP"
az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table

az containerapp update --name version-page --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APP_MESSAGE="Hello from a setting I changed" APP_SECRET=secretref:demo-secret \
  --revision-suffix v3

az containerapp show --name version-page --resource-group "$RESOURCE_GROUP" --query "properties.template.containers[0].env"
curl -s "https://$FQDN"
```

`secret list` prints the secret's name and no value (adding `--show-values` would print it). The revision list still shows
the one revision from the last lab: setting a secret did not make a new one. After the update, `env` lists `APP_MESSAGE` with its `value` and `APP_SECRET` with a `secretRef`,
never the secret itself. The page shows the new message and `Secret set: yes`; it never shows the secret's value.

A running revision does not pick up a *changed* secret value by itself: restart it with
`az containerapp revision restart --name version-page --resource-group "$RESOURCE_GROUP" --revision <revision-name>`, or make
a new revision.

### Split traffic between two revisions

Splitting traffic needs the revisions to stay active side by side, which is multiple revision mode. Switch to it, pin all
traffic to the revision that is live now, then make a second revision (the same image with a different message, so the page
tells them apart):

```bash
az containerapp revision set-mode --name version-page --resource-group "$RESOURCE_GROUP" --mode multiple

STABLE=$(az containerapp show --name version-page --resource-group "$RESOURCE_GROUP" --query properties.latestRevisionName --output tsv)
az containerapp ingress traffic set --name version-page --resource-group "$RESOURCE_GROUP" --revision-weight "$STABLE=100"

az containerapp update --name version-page --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APP_MESSAGE="Hello from the new revision" --revision-suffix v4
NEW=$(az containerapp show --name version-page --resource-group "$RESOURCE_GROUP" --query properties.latestRevisionName --output tsv)

az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
az containerapp ingress traffic show --name version-page --resource-group "$RESOURCE_GROUP"
```

Changing the mode does not create a revision. Both revisions are active, and `STABLE` still carries the traffic. Now send 20%
to the new one (the weights must add up to 100) and count what answers. `load.py` sends requests from several workers at once;
`--count Message` counts the page's message line:

```bash
az containerapp ingress traffic set --name version-page --resource-group "$RESOURCE_GROUP" \
  --revision-weight "$STABLE=80" "$NEW=20"

python load.py "https://$FQDN" --seconds 10 --count Message
```

The output has one line per message with its number of requests, and a total. The split is a share of requests, and each
request is assigned at random, so the numbers come out close to 80:20 and never exactly. Run it once and read the real
numbers: running it again until it looks right would prove nothing.

When you are happy with the new revision, send it everything. `latest` always means the newest revision, so later updates in
the next labs take the traffic once they are ready. Then deactivate the old one: an active revision scales on its own and uses
resources even when it gets no traffic.

```bash
az containerapp ingress traffic set --name version-page --resource-group "$RESOURCE_GROUP" --revision-weight latest=100
az containerapp revision deactivate --name version-page --resource-group "$RESOURCE_GROUP" --revision "$STABLE"
az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table --all
```

### Generate HTTP traffic and observe replicas

A scale rule is part of the template, so adding one makes a new revision. This one is an HTTP rule: add a replica when the
number of concurrent requests goes above 1, up to 5 replicas, and none at all when nobody is asking. (`app.yaml` set 0 to 3
replicas and no rule, so the default HTTP rule applied until now.) The small threshold makes a small load enough. Microsoft
Learn defines "concurrent requests" here as the requests of the last 15 seconds divided by 15, so it is a rate, not a count
of requests in flight.

```bash
az containerapp update --name version-page --resource-group "$RESOURCE_GROUP" \
  --min-replicas 0 --max-replicas 5 \
  --scale-rule-name http-load --scale-rule-http-concurrency 1 \
  --revision-suffix v5

az containerapp replica list --name version-page --resource-group "$RESOURCE_GROUP" --query "[].name" --output tsv
```

With nobody asking the replica list can be empty. Send 90 seconds of load in one terminal, and count the replicas in another:

```bash
python load.py "https://$FQDN" --seconds 90 --workers 10
```

```bash
source .env
for i in 1 2 3 4 5 6; do
  az containerapp replica list --name version-page --resource-group "$RESOURCE_GROUP" --query "length(@)" --output tsv
  sleep 15
done
```

The replica count climbs while the load runs, and `load.py` ends with one line per replica that answered: compare those host
names with the ones `az containerapp replica list --query "[].name"` prints. Replica numbers are a target, not a promise, so
a count one above or below what you expect is not an error.

Now stop sending requests and keep looking at the replica count. Scaling in takes a while: the scale behavior table in
Microsoft Learn lists a 300-second scale-down stabilization window and a 300-second cool-down before the last replica goes,
so expect several minutes before the list is empty, and read the clock rather than a promise. With zero replicas nothing is
billed for the app. The next request starts a replica again, and that first answer is slower (a cold start):

```bash
time curl -s -o /dev/null "https://$FQDN"
```

### Troubleshoot logs, revisions and connectivity

Ask the same three questions in this order: which revision is serving and is it healthy (the revision list), what the platform
says about it (the system log), and what the app says about itself (the console log). `az containerapp logs show` reads one
revision, replica and container at a time, the latest revision by default; name another with `--revision` or `--replica`.

**A revision that cannot start.** Point the app at a tag that does not exist:

```bash
az containerapp update --name version-page --resource-group "$RESOURCE_GROUP" \
  --image "$REGISTRY.azurecr.io/version-page:9.9" --revision-suffix broken

az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table --all
az containerapp logs show --name version-page --resource-group "$RESOURCE_GROUP" --type system
curl -s "https://$FQDN"
```

Read what the update command prints, then the revision list and the system log: the failure to pull the image is in what the
platform says, not in the app's own log (the app never started). The page keeps answering with the version that was live
before: traffic only moves to a revision once it is ready. Fix it with the right tag and a suffix that was not used before
(a revision suffix can be used only once):

```bash
az containerapp update --name version-page --resource-group "$RESOURCE_GROUP" \
  --image "$REGISTRY.azurecr.io/version-page:2.0" --revision-suffix fixed
```

**A setting that is wrong.** Now break the connection instead: tell the ingress to send traffic to a port nothing listens on.
Ingress belongs to the whole app, so this does not create a revision:

```bash
az containerapp ingress update --name version-page --resource-group "$RESOURCE_GROUP" --target-port 9000
curl -s -o /dev/null -w "%{http_code}\n" --max-time 30 "https://$FQDN"
```

The page is not served any more. A wrong port rarely says "port" anywhere: look for a revision that is not healthy, then ask the
app where it listens, and compare that with the ingress:

```bash
az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
az containerapp logs show --name version-page --resource-group "$RESOURCE_GROUP"
az containerapp ingress show --name version-page --resource-group "$RESOURCE_GROUP" --query "{external:external, targetPort:targetPort}"
```

The console log is the app's own output: gunicorn prints `Listening at: http://0.0.0.0:8000` when it starts, while the ingress
says 9000. The revision's health can take a few minutes to change, so look again before you decide nothing happened. Put the
port back and the page returns:

```bash
az containerapp ingress update --name version-page --resource-group "$RESOURCE_GROUP" --target-port 8000
curl -s -o /dev/null -w "%{http_code}\n" "https://$FQDN"
```

## Clean up

```bash
az group delete --name rg-demo-ai200-m3-aca --yes --no-wait
```

Then delete `.env` and `app.rendered.yaml`: they name resources that no longer exist.

Cost: a container app is billed for the resources its replicas use while they run, and not at zero replicas. The registry costs
money per day while it exists, and the environment's Log Analytics workspace is billed as its own service, so delete the group
when you are done rather than leaving the section standing.
