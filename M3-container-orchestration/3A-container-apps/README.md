# 3A · Azure Container Apps

Azure Container Apps runs containers without a server or a cluster to look after. In this section you deploy a versioned API,
the version page, from a YAML file, ship a new version as a new revision, give it settings and a secret (one of them kept in
Key Vault), split traffic between two revisions and give testers a label of their own, scale it on HTTP traffic (down to zero and
back), keep one client on one replica with session affinity, run a scheduled job beside it, and troubleshoot it when something is
broken. You watch every step on the page itself: it shows the version, the image tag, the message, whether a secret arrived, and
which replica answered.

![What you build in this section: the version page as a container app, pulled from your registry with a managed identity, split between an old and a new revision, scaled on HTTP traffic, with a scheduled job beside it](images/what-you-build.png)

## Starting state

This section starts from a registry that already holds the image, because Azure Container Registry and managed identities are
taught in their own sections. `setup.sh` makes it, off camera:

- a resource group, `rg-demo-ai200-m3-aca`
- a container registry with two images built from [`version-page/`](version-page/): `version-page:1.0` and `version-page:2.0`
- a user-assigned managed identity with the `AcrPull` role on that registry, so the app can pull without a password
- a key vault with one fake secret, `backend-api-key`, and the `Key Vault Secrets User` role for the same identity, because Key
  Vault is taught in section 2A (the lectures "Create a key vault and store a secret" and "Retrieve a Key Vault secret using Python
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
`rg-demo-ai200-m3-aca` and `eastus2`) and writes the names the labs use into `.env`. Run `source .env` in every new terminal.
The role assignment can take a few minutes to apply: if the first deployment reports a problem pulling the image, wait a
little and run it again.

## Lectures

| Lecture | What it uses |
|---|---|
| Container Apps: environment, app, revision and replica | no files: a concept |
| Deploy a private container to Azure Container Apps | [`app.yaml`](app.yaml), README section below (the job at its end runs on the environment it made) |
| Ingress: external, internal, HTTP and TCP | no files: a concept (the `ingress:` block of [`app.yaml`](app.yaml) is where it is set; the optional custom domain steps are in the README section "Add a custom domain") |
| Deploy a new application version | [`app.yaml`](app.yaml) (its `probes` entry), README section below |
| Configure environment variables and secrets | README section below (the key vault it reads is made by [`setup.sh`](setup.sh)) |
| Single and multiple revision modes | no files: a concept (the command that switches the mode is typed in the next lab, and the way back to single mode in "Generate HTTP traffic and observe replicas") |
| Split traffic between two revisions | [`load.py`](load.py), README section below |
| Scaling rules, KEDA and scale to zero | no files: a concept |
| Generate HTTP traffic and observe replicas | [`load.py`](load.py), README section below |
| Troubleshoot logs, revisions and connectivity | [`version-page/Dockerfile`](version-page/Dockerfile) (the request lines of the log), README section below |

The labs continue from one another: each starts from what the one before it left running. In a new terminal, run `source .env`
and set `FQDN` again (the command is in the first lab) before you continue.

### Deploy a private container to Azure Container Apps

First the environment. It is the boundary around apps (and jobs) that share a network, a Dapr setup and a log destination, and
YAML cannot create it. A resource provider must be registered before the first Container Apps resource, so register the two
providers first. `setup.sh` already did it, so typing it again changes nothing:

```bash
source .env
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait
az containerapp env create --name version-page-env --resource-group "$RESOURCE_GROUP" --location "$LOCATION" \
  --enable-workload-profiles
az containerapp env workload-profile list --name version-page-env --resource-group "$RESOURCE_GROUP" --output table
```

`--enable-workload-profiles` is on by default (the CLI reference lists `true` as its default), so the flag changes nothing here,
but it is the switch that lets each app set its own CPU and memory (`resources:` in `app.yaml`). Two other switches of this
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

Last, a job in the same environment. An app provides an ongoing service endpoint even if its replicas scale to zero; a job runs a task for a
finite time and then stops. The version page never ends, so the job uses Microsoft's public sample image, which waits a few
seconds, prints a message and stops. The schedule is the trigger type `Schedule` and a cron expression: `*/2 * * * *` is every
two minutes, and cron expressions in a job are evaluated in UTC:

```bash
az containerapp job create --name version-page-job --resource-group "$RESOURCE_GROUP" \
  --environment version-page-env --trigger-type Schedule --cron-expression "*/2 * * * *" \
  --replica-timeout 1800 --replica-retry-limit 0 --parallelism 1 --replica-completion-count 1 \
  --image mcr.microsoft.com/k8se/quickstart-jobs:latest --cpu 0.25 --memory 0.5Gi
```

Wait a few minutes, then list the job's executions. The scheduled runs appear here with their status:

```bash
az containerapp job execution list --name version-page-job --resource-group "$RESOURCE_GROUP" --output table
```

Now start it by hand:

```bash
az containerapp job start --name version-page-job --resource-group "$RESOURCE_GROUP"
az containerapp job execution list --name version-page-job --resource-group "$RESOURCE_GROUP" --output table
```

`job start` runs the job once, now, whatever its trigger type is. It does not set a recurrence: the schedule comes from the
trigger type and the cron expression you gave `job create`. Look back at the order you typed: register the provider, create the
environment, create the job. The environment has to exist before a job can be created in it. Delete the job now, so it stops
running every two minutes:

```bash
az containerapp job delete --name version-page-job --resource-group "$RESOURCE_GROUP" --yes
```

### Add a custom domain

This part is optional: it needs a domain you own, so no other lab depends on it. A custom domain with HTTPS takes five steps, in
this order:

1. **Enable ingress.** It is already on: `app.yaml` has `external: true`, and a managed certificate also needs HTTP ingress that
   is open to the internet.
2. **Add the DNS records** at your domain provider. For a subdomain such as `app.<your-domain>`, a CNAME record points it at the
   app's own address, and a TXT record, `asuid.app`, holds the domain verification code. The two values:

   ```bash
   az containerapp show --name version-page --resource-group "$RESOURCE_GROUP" --query "properties.configuration.ingress.fqdn" --output tsv
   az containerapp show --name version-page --resource-group "$RESOURCE_GROUP" --query "properties.customDomainVerificationId" --output tsv
   ```

   (An apex domain uses an A record to the environment's IP address instead, and `asuid` as the TXT host.)
3. **Add the domain** to the app:

   ```bash
   az containerapp hostname add --hostname app.<your-domain> --name version-page --resource-group "$RESOURCE_GROUP"
   ```

4. **Validate the domain.** Container Apps checks the DNS records to see that you own the domain. In the portal this is the
   **Validate** button. In the CLI the check happens in the next command, with `--validation-method` (`CNAME` for a subdomain).
5. **Bind the certificate**, the last step: HTTPS works only after it. In the portal this is the **Add** button. The CLI command
   binds a free managed certificate, and it takes several minutes:

   ```bash
   az containerapp hostname bind --hostname app.<your-domain> --name version-page --resource-group "$RESOURCE_GROUP" \
     --environment version-page-env --validation-method CNAME
   ```

The page `https://app.<your-domain>` then answers like the app's own address. To bring your own certificate instead of a managed
one, `az containerapp env certificate upload` uploads it to the environment first. In the portal, steps 3 to 5 are on the app's
**Custom domains** page.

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

The new revision also has the readiness probe from `app.yaml`, because an update changes only what it names:

```bash
az containerapp show --name version-page --resource-group "$RESOURCE_GROUP" --query "properties.template.containers[0].probes"
```

The list includes the `Readiness` probe. In single revision mode the traffic moves to the new revision only after its replicas
pass their readiness probe. That is what the probe is for: a **readiness** probe says whether a replica may get requests, a
**liveness** probe restarts a container that is stuck, a **startup** probe checks that the application has started, which helps a
slow start, and a TCP probe only checks that a port answers, where an HTTP probe asks the application itself. A probe does not
keep a replica alive or warm: the minimum replica count does that, and the scaling lab below uses it.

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

`demo-secret` is stored inside the app's environment: it is a Container Apps secret. When the key has to live outside the app's
environment, the place is Key Vault, and what it holds is a **secret** (a Key Vault *key* is for signing and encryption, not for an
API key). `setup.sh` already made the vault, a fake API key in it named `backend-api-key`, and gave the app's managed identity the
`Key Vault Secrets User` role, the role that reads secret values (section 2A teaches the vault and the role). Here you teach the
app's side: a Container Apps secret that is a *reference* to the Key Vault secret, which the app reads with its managed identity
(`identityref:`):

```bash
source .env
az containerapp secret set --name version-page --resource-group "$RESOURCE_GROUP" \
  --secrets "backend-api-key=keyvaultref:$SECRET_URI,identityref:$IDENTITY_ID"
az containerapp secret list --name version-page --resource-group "$RESOURCE_GROUP"

az containerapp update --name version-page --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APP_SECRET=secretref:backend-api-key --revision-suffix v3kv
az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
curl -s "https://$FQDN" | grep Secret
```

If `secret set` reports an authentication problem, the role assignment of `setup.sh` has not applied yet: wait a few minutes and run
it again. `secret list` shows the name and no value. The revision list shows a new revision, `v3kv`: the `secretref` in the
template changed, the same as before. The page says `Secret set: yes`, and no second credential was stored anywhere: Container
Apps read the vault with the app's identity. The address has no version at the end, so the app uses the latest version of the secret and
picks up a newer one within 30 minutes (a revision that uses it in an environment variable restarts by itself to read it); put a
version at the end of the address to keep a fixed one.

Two choices decide this setup. Where the key lives: a Key Vault *secret*, not a Key Vault key, and not a
Container Apps secret, which lives inside the app's environment. How the app gets in: a *managed identity*, which has no credential
for anyone to keep; a service principal configured with a client secret or certificate requires you to manage that credential (federation is another option). AKS workload identity is a separate mechanism for Kubernetes workloads, not the managed identity attached to this Container App.

For an ordinary Container Apps secret whose literal value changes, do not assume a running revision picks up the new value by itself. This is different from the versionless Key Vault reference above. Restart the affected revision with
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

That is a canary: a small share of real requests tries the new revision while the old one, which never stopped, serves the rest.
Traffic splitting is the setting that gives a percentage. Restarting a revision or adding replicas changes capacity, not which
revision gets the requests.

Raise the share in a second step, watch, and go back if the new revision looks worse. Going back is one command, because the old
revision is still running:

```bash
az containerapp ingress traffic set --name version-page --resource-group "$RESOURCE_GROUP" \
  --revision-weight "$STABLE=50" "$NEW=50"
python load.py "https://$FQDN" --seconds 10 --count Message

# if the new revision turned out worse (say, errors went up), this puts all the traffic back on the old one
az containerapp ingress traffic set --name version-page --resource-group "$RESOURCE_GROUP" \
  --revision-weight "$STABLE=100"
python load.py "https://$FQDN" --seconds 10 --count Message
```

Once the routing change settles, successful responses should contain only the old message. Check the failure count separately. That is the rollback: a weight moved without creating a new revision. If its replicas have scaled to zero, the old revision may still need time to wake up. (Nothing was wrong with the new revision in this lab, so the next steps use it.)

**A label for testers.** A label is a name for one revision, with a URL of its own. Testers call that URL whatever the weights are,
so they try the new revision while production stays on the old one. Labels are most useful in multiple revision mode, which is
where you are:

```bash
az containerapp revision label add --name version-page --resource-group "$RESOURCE_GROUP" --label test --revision "$NEW"
```

In the Azure portal, open the app, go to **Revision management** and select the revision: the label's URL is in the revision
details pane. Copy it, and call it beside the app's own address:

```bash
LABEL_URL="<the label URL from the portal>"
curl -s "$LABEL_URL" | grep Message
curl -s "https://$FQDN" | grep Message
```

The label's URL answers with the new revision's message. The app's own address answers with the old revision's, which has all the
traffic. When the next candidate arrives, move the label to it in **Revision management**: the URL does not change, so the testers
keep one address. Weights share the app's own address between revisions; a label's address goes to one revision, and the two work
independently.

When you are happy with the new revision, send it everything. `latest` always means the newest revision, so later updates in
the next labs take the traffic once they are ready. Then deactivate the old one, but only after you are sure: until then
it is the quick way back, and an active revision scales on its own and uses resources even when it gets no traffic.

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
so expect several minutes before the list is empty, and read the clock rather than a promise. At zero replicas, this Consumption app has no replica CPU or memory usage to bill. Other charges can still apply. The next request can start a replica again, and the first answer may be slower (a cold start):

```bash
time curl -s -o /dev/null "https://$FQDN"
```

To keep one replica ready for the first request, set a minimum. The readiness probe says when a replica may get requests; the
minimum says how many replicas the platform should maintain. Both matter for availability, but setting a minimum of one is not a guarantee of uninterrupted service. The scale limits are part of the
template, so this makes a new revision:

```bash
az containerapp update --name version-page --resource-group "$RESOURCE_GROUP" --min-replicas 1 --revision-suffix v6
time curl -s -o /dev/null "https://$FQDN"
```

Wait for the minimum of one to be ready and compare the actual response time; it may be quicker because a replica is already running. The probe could not do that: it checks a replica, and it does not
start one or keep one. A replica that stays running is billed while it runs, so the zero from before is the cheaper setting for an
app that can wait for a cold start.

**Session affinity** keeps one client on one replica: the ingress sets a cookie and sends the requests that carry it to the same
replica. It works with HTTP ingress, which this app has, and only in single revision mode: TCP has no cookies, and multiple
revision mode is not supported. You switched to multiple mode in the traffic lab, so go back first (changing the mode does not
create a revision), then turn affinity on:

```bash
az containerapp revision set-mode --name version-page --resource-group "$RESOURCE_GROUP" --mode single
az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table --all
az containerapp ingress sticky-sessions set --name version-page --resource-group "$RESOURCE_GROUP" --affinity sticky
az containerapp ingress sticky-sessions show --name version-page --resource-group "$RESOURCE_GROUP"
```

The revision list shows what the switch did to the revisions. In the portal, session affinity is on the app's **Ingress** page: set
**Session affinity** to **Enabled** and select **Save**. To see it work there must be several replicas, so send load in a second
terminal:

```bash
python load.py "https://$FQDN" --seconds 60 --workers 10
```

When the replica list in the first terminal shows more than one name, ask ten times with a cookie jar, then ten times without:

```bash
az containerapp replica list --name version-page --resource-group "$RESOURCE_GROUP" --query "[].name" --output tsv

rm -f cookies.txt
for i in $(seq 1 10); do curl -s -c cookies.txt -b cookies.txt "https://$FQDN" | grep "Answered by"; done | sort | uniq -c
for i in $(seq 1 10); do curl -s "https://$FQDN" | grep "Answered by"; done | sort | uniq -c
```

The first loop keeps its cookie in `cookies.txt`, so it is one client: one replica answers the requests, unless that replica goes
away, because a client can be sent to a new replica when its old one is no longer available. The second loop sends no cookie, so
each request is a new client and the requests spread over the replicas. Turn affinity off again:

```bash
az containerapp ingress sticky-sessions set --name version-page --resource-group "$RESOURCE_GROUP" --affinity none
```

Leave session affinity off unless the app needs it: without it, the ingress spreads requests more evenly across replicas.

### Troubleshoot logs, revisions and connectivity

Ask the same three questions in this order: which revision is serving and is it healthy (the revision list), what the platform
says about it (the system log), and what the app says about itself (the console log). `az containerapp logs show` reads one
revision, replica and container at a time, the latest revision by default; name another with `--revision` or `--replica`.

**Watch the log as it happens.** Log streaming shows the console output while it is written. The Dockerfile starts `gunicorn` with
`--access-logfile -`, so the app writes one line per request to its console. In one terminal start the stream, and in a second
terminal (run `source .env` and set `FQDN` again first) ask the page a few times:

```bash
az containerapp logs show --name version-page --resource-group "$RESOURCE_GROUP" --type console --follow --tail 20
```

```bash
for i in 1 2 3 4 5; do curl -s -o /dev/null "https://$FQDN"; done
```

The request lines arrive in the first terminal as the requests are made; stop the stream with Ctrl+C. `--tail` is how many earlier
lines it shows first. In the portal this is **Log stream** under Monitoring. If the app has several replicas, the stream follows
one of them: name it with `--replica` (`az containerapp replica list` lists them).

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
before: traffic only moves to a revision once it is ready, which is how single revision mode works, the mode you switched back
to in the last lab. Fix it with the right tag and a suffix that was not used before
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

The page is not served any more. A wrong port rarely says "port" anywhere: look at the revision list, then ask the app where it
listens, and compare that with the ingress:

```bash
az containerapp revision list --name version-page --resource-group "$RESOURCE_GROUP" --query "$REVISIONS" --output table
az containerapp logs show --name version-page --resource-group "$RESOURCE_GROUP" --tail 300
az containerapp ingress show --name version-page --resource-group "$RESOURCE_GROUP" --query "{external:external, targetPort:targetPort}"
```

The console log is the app's own output: gunicorn prints `Listening at: http://0.0.0.0:8000` when it starts, while the ingress
says 9000. (`--tail 300` reaches back to the start-up lines, because the log also fills with one line per request, and you may see
`GET /health` lines from the readiness probe among them.) The readiness probe of `app.yaml` asks port 8000 directly, where the app does answer, so the revision can appear
healthy while the page is down, although other platform probes may also report a problem. Do not rely on the revision list alone. Ask the app from the inside instead, with the
container console, which is a shell in a running replica. Exit it with Ctrl-D:

```bash
az containerapp exec --name version-page --resource-group "$RESOURCE_GROUP" --command sh
```

```bash
python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read().decode())"
```

The second command runs inside the replica, and the app answers on port 8000 from there: the app is fine, and the ingress says
the wrong port. In the portal the console is **Console** under Monitoring.

The two tools are different: log streaming is output you read as it is written, and the console is a shell you type into. The other
places to look are for other questions: Log Analytics keeps logs for queries over time (the monitoring module comes back to it),
and metrics are numbers, such as CPU and requests. Neither is a live console. Put the port back and the page returns:

```bash
az containerapp ingress update --name version-page --resource-group "$RESOURCE_GROUP" --target-port 8000
curl -s -o /dev/null -w "%{http_code}\n" "https://$FQDN"
```

## Clean up

```bash
az group delete --name rg-demo-ai200-m3-aca --yes --no-wait
```

Then delete `.env`, `app.rendered.yaml` and `cookies.txt`: the first two name resources that no longer exist. A deleted key vault
is kept in a soft-deleted state and holds its name for the retention period; the name here is random, so this does not get in
the way.

Cost: the Consumption profile bills replica resource usage and applicable requests; at zero replicas there is no replica CPU or memory usage. Dedicated workload profiles have a different billing model. The registry and Log Analytics can incur separate charges, so delete the dedicated lab group when you finish. See [Container Apps billing](https://learn.microsoft.com/en-us/azure/container-apps/billing).
