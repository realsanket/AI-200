# 5B · Event-driven scaling with KEDA

A queue fills with document jobs, and a worker takes them one at a time. When the queue is long, one worker is not enough;
when it is empty, no worker is needed at all. This section runs the document-processing worker as an Azure Container App
and scales it on the length of the queue, using a KEDA scale rule: a target of 10 messages per replica, a minimum of 0
replicas and a maximum of 5.

The worker does no real work. It receives a job, sleeps for a few seconds to pretend, completes the job, and prints which
replica handled it. The point is the scaling.

## Starting state

This section starts from an app that is ready to deploy. `setup.sh` makes everything around it, because each of these is
taught in its own section:

- a resource group, a Service Bus namespace and a queue, `document-jobs` (Azure Service Bus),
- a container registry that holds the worker image, built in the cloud with `az acr build` (Azure Container Registry),
- a Container Apps environment (Azure Container Apps),
- a user-assigned managed identity that can pull the image from the registry and receive jobs from the queue (managed
  identities), and your own sender role on the queue so you can fill it.

The app itself, with its scale rule, is what you create in the lecture.

You need an Azure subscription, the Azure CLI signed in with `az login`, Python 3.13, and the right to assign roles. The
script installs the `containerapp` extension of the Azure CLI with preview features on, because the flag that lets a scale
rule use a managed identity is a preview flag.

```bash
./setup.sh
```

It takes a few minutes. It prints what it made and writes the values the next steps use into `.env`; it takes optional
arguments, `[resource-group] [location]`, which default to `rg-demo-ai200-m5-keda` and `eastus2`. Role assignments take a few
minutes to take effect.

Set up Python for `send-jobs.py`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Lectures

| Lecture | Files |
|---|---|
| Scale a container app on queue length with KEDA | the README section below, [worker/](worker/), [send-jobs.py](send-jobs.py) |

## Labs

### Scale a container app on queue length with KEDA

The worker is in [worker/worker.py](worker/worker.py). It receives one job at a time from the queue in peek-lock mode,
sleeps, completes the job, and prints the name of the replica it runs in. Container Apps puts that name in the
`CONTAINER_APP_REPLICA_NAME` environment variable. It signs in with `DefaultAzureCredential`: in Azure that is the managed
identity, and because the identity is user-assigned the app must say which one, with the `AZURE_CLIENT_ID` environment
variable. The worker has no web address; the scale rule is the only thing that starts it.

Load the values `setup.sh` wrote into your shell:

```bash
set -a; source .env; set +a
```

Create the container app. This is the whole lecture in one command:

```bash
az containerapp create \
  --name document-worker \
  --resource-group $RESOURCE_GROUP \
  --environment $ENVIRONMENT \
  --image $REGISTRY.azurecr.io/document-worker:1.0 \
  --user-assigned $IDENTITY_ID \
  --registry-server $REGISTRY.azurecr.io \
  --registry-identity $IDENTITY_ID \
  --env-vars AZURE_CLIENT_ID=$IDENTITY_CLIENT_ID \
             SERVICEBUS_FULLY_QUALIFIED_NAMESPACE=$SERVICEBUS_FULLY_QUALIFIED_NAMESPACE \
             QUEUE_NAME=$QUEUE_NAME \
             PROCESSING_SECONDS=10 \
  --min-replicas 0 \
  --max-replicas 5 \
  --scale-rule-name queue-length \
  --scale-rule-type azure-servicebus \
  --scale-rule-metadata "queueName=$QUEUE_NAME" "namespace=$SERVICEBUS_NAMESPACE" "messageCount=10" \
  --scale-rule-identity $IDENTITY_ID
```

What each part does:

| Flag | What it does |
|---|---|
| `--user-assigned`, `--registry-server`, `--registry-identity` | Gives the app the identity and pulls the image from the private registry with it, with no registry password. |
| `--env-vars` | The settings the worker reads. `PROCESSING_SECONDS` is how long it pretends to work on each job. |
| `--min-replicas 0` | When nothing waits in the queue the app scales to zero. No usage charges are incurred at zero replicas. |
| `--max-replicas 5` | The most replicas the rule can ask for, however long the queue gets. |
| `--scale-rule-type azure-servicebus` | The name of the KEDA scaler for Service Bus, copied from its specification. |
| `--scale-rule-metadata` | The scaler's settings, also copied from the KEDA specification: the queue to watch, the namespace by its short name, and `messageCount`, the number of messages one replica should be responsible for. |
| `--scale-rule-identity` | The scaler reads the queue with the managed identity instead of a connection string stored in the app. The identity needs the Service Bus data receiver role. |

The app has no ingress. Without a scale rule or a minimum of one replica it would scale to zero and never start again. The
scale rule is what wakes it.

#### Watch it scale

KEDA divides the number of waiting messages by `messageCount` and rounds up: `desiredReplicas = ceil(currentMetricValue /
targetMetricValue)`. With 35 jobs waiting and a target of 10 per replica, that asks for `ceil(35 / 10) = 4` replicas, which is
under the maximum of 5.

First look at the replicas. With an empty queue the app scales to zero, so once the cool down is over the first command
prints nothing. The second command shows how many jobs are waiting:

```bash
az containerapp replica list --name document-worker --resource-group $RESOURCE_GROUP --query "[].name" --output tsv
az servicebus queue show --resource-group $RESOURCE_GROUP --namespace-name $SERVICEBUS_NAMESPACE --name $QUEUE_NAME --query countDetails.activeMessageCount
```

Fill the queue with 35 jobs. Pass another number to send more or fewer:

```bash
python send-jobs.py
```

Then watch the replicas appear. Press Ctrl+C to stop the loop:

```bash
while true; do date +%T; az containerapp replica list --name document-worker --resource-group $RESOURCE_GROUP --query "[].name" --output tsv; sleep 15; done
```

In a second terminal, follow the worker's log. Every line starts with the name of the replica that printed it:

```bash
az containerapp logs show --name document-worker --resource-group $RESOURCE_GROUP --type console --follow --tail 20
```

The log of a single replica is shown at a time. To follow another one, give its name with `--replica`.

When the queue is drained, the replicas stay for a while and then drop to zero. If no replica ever appears, read the
system log, which shows what the platform did as the app scaled:

```bash
az containerapp logs show --name document-worker --resource-group $RESOURCE_GROUP --type system --tail 50
```

#### The picture is not the clock

The number of replicas in a picture is illustrative. Real scaling includes polling, cool down and message-processing
behavior:

- KEDA checks the queue every 30 seconds by default, so a replica does not start the moment the jobs arrive. Starting it takes
  time as well.
- The first poll that finds waiting jobs scales the app to 1. After that, the scale-up steps grow 1, 4, 8, 16, 32 and so on,
  up to the maximum: each poll scales to the smallest of the maximum, the desired count, and the larger of 4 and twice the
  current count.
- The queue keeps shrinking while the app scales, because the first replicas are already completing jobs. The next poll
  therefore sees fewer messages, and you may see fewer replicas than the formula gave for the full queue.
- Replica quantities are a target amount, not a guarantee.
- When the queue is empty, KEDA waits 300 seconds, the cool down period, before it scales the app to zero. The cool down only
  applies to the step from the last replica to zero. Other replicas are removed without waiting.
- When a replica is removed, the platform sends its container a SIGTERM and stops it with SIGKILL if it has not exited after
  30 seconds. A job that was received but not completed is not lost: its lock runs out, one minute by default, and another
  replica receives it. Processing a job twice must be safe.

The maximum is the only thing between a flood of jobs and a bill: replicas are charged while they run. If you change the rule
later, `az containerapp update` takes the same `--scale-rule-*` flags, and a rule you add this way replaces the existing one.

## Clean up

```bash
az group delete --name rg-demo-ai200-m5-keda --yes --no-wait
```

The Service Bus namespace and the container registry cost money while they exist, even when the queue is empty and the app is
at zero replicas. Replicas are charged while they run. Delete the group when you are done.
