# Event-driven scaling with KEDA (part of 5A · Azure Container Apps)

Part of [Azure Container Apps](../README.md), in its own folder, with its own `setup.sh` and its own resource group.

A queue fills with document jobs (our made-up online shop SketchCart summarizes the product manuals its suppliers upload), and a worker takes them one at a time. When the queue is long, one worker is not enough;
when it is empty, no worker is needed at all. These labs run the document-processing worker as an Azure Container App
and scale it on the length of the queue, using a KEDA scale rule: a target of 10 messages per replica, a minimum of 0
replicas and a maximum of 5.

![What you build in this section: a container app that scales from 0 to 5 replicas on the length of a Service Bus queue, and a second app that does the same on a Storage queue](images/what-you-build.png)

The worker does no real work. It receives a job, sleeps for a few seconds to pretend, completes the job, and prints which
replica handled it. The point is the scaling.

## Starting state

This section starts from an app that is ready to deploy. `setup.sh` makes everything around it, because each of these is
taught in its own section:

- a resource group, a Service Bus namespace and a queue, `document-jobs` (Azure Service Bus),
- a storage account with a queue, also called `document-jobs`, for the second lab (Azure Storage queues),
- a container registry that holds the worker image, built in the cloud with `az acr build` (Azure Container Registry),
- a Container Apps environment (Azure Container Apps),
- a user-assigned managed identity that can pull the image from the registry and receive jobs from both queues (managed
  identities), and your own sender roles on both queues so you can fill them.

The apps themselves, with their scale rules, are what you create in the labs. Both labs start from here: you can do either one
without the other.

You need an Azure subscription, the Azure CLI signed in with `az login`, Python 3.13, and the right to assign roles. The
script installs the `containerapp` extension of the Azure CLI with preview features on, because the flag that lets a scale
rule use a managed identity is a preview flag.

```bash
./setup.sh
```

It takes a few minutes. It prints what it made and writes the values the next steps use into `.env`; it takes optional
arguments, `[resource-group] [location]`, which default to `rg-demo-ai200-keda` and `eastus2`. Role assignments take a few
minutes to take effect.

Set up Python for `send-jobs.py` and `send-jobs-storage.py`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Lectures

| Lecture | Files |
|---|---|
| Understanding KEDA and event-driven autoscaling | no files: a concept (the notes on [the three parts of a scale rule](#the-three-parts-of-a-scale-rule) and on [the clock](#the-picture-is-not-the-clock)) |
| Scale Azure Container Apps using Azure Service Bus queue length | [the first lab](#scale-azure-container-apps-using-azure-service-bus-queue-length), [setup.sh](setup.sh), [worker/](worker/), [send-jobs.py](send-jobs.py) |
| Scale Azure Container Apps using Azure Storage Queue | [the second lab](#scale-azure-container-apps-using-azure-storage-queue), [setup.sh](setup.sh), [worker/](worker/), [send-jobs-storage.py](send-jobs-storage.py) |

## Labs

### Scale Azure Container Apps using Azure Service Bus queue length

The worker is in [worker/worker.py](worker/worker.py). It receives one job at a time from the queue in peek-lock mode,
sleeps, completes the job, and prints the name of the replica it runs in. (It can also read an Azure Storage queue: that is
the second lab.) Container Apps puts that name in the
`CONTAINER_APP_REPLICA_NAME` environment variable. It signs in with `DefaultAzureCredential`: in Azure that is the managed
identity, and because the identity is user-assigned the app must say which one, with the `AZURE_CLIENT_ID` environment
variable. The worker has no web address; the scale rule is the only thing that starts it.

Load the values `setup.sh` wrote into your shell:

```bash
source .env
```

Create the container app. This is the whole lab in one command:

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
| `--scale-rule-identity` | The scaler reads the queue with the managed identity instead of a connection string stored in the app. The identity needs the Service Bus data receiver role. The portal doesn't support a managed identity in a scale rule, so this lab uses the command. |

The app has no ingress. Without a scale rule or a minimum of one replica it would scale to zero and never start again. The
scale rule is what wakes it.

#### The three parts of a scale rule

Every scale rule has three parts, and the command above shows all three:

| Part | In the command | What it says |
|---|---|---|
| The scaler type | `--scale-rule-type azure-servicebus` | Which KEDA scaler reads the queue. |
| The metadata | `--scale-rule-metadata "queueName=..." "namespace=..." "messageCount=10"` | What to read: the queue, where it is, and the threshold, the number of waiting messages one replica should be responsible for. |
| The authentication | `--scale-rule-identity $IDENTITY_ID` | How the scaler signs in: here with the managed identity, with no connection string stored in the app. |

What the rule scales is the container app's replicas. The rule does not start or stop the worker's code: it asks the platform
for more or fewer replicas of the app, between the minimum and the maximum. The minimum defaults to 0 and the maximum to 10
replicas. This lab sets the maximum to 5. Setting it is how you cap the cost of a flood of jobs.

#### Watch it scale

KEDA divides the number of waiting messages by `messageCount` and rounds up: `desiredReplicas = ceil(currentMetricValue /
targetMetricValue)`. With 35 jobs waiting and a target of 10 per replica, that asks for `ceil(35 / 10) = 4` replicas, which is
under the maximum of 5.

In the portal, watch the app's **Revisions and replicas** page (select **Refresh** now and then), **Log stream**, and the
queue's count of active messages in the Service Bus namespace. The commands below show the same from the terminal.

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
  applies to the step from the last replica to zero. Before that, Container Apps scales down slowly on
  purpose: it looks at the last 300 seconds and takes the highest number of replicas it needed in that time.
- When a replica is removed, the platform sends its container a SIGTERM and stops it with SIGKILL if it has not exited after
  30 seconds. A job that was received but not completed is not lost: its lock runs out, one minute by default, and another
  replica receives it. Processing a job twice must be safe.

The maximum is the only thing between a flood of jobs and a bill: replicas are charged while they run. If you change the rule
later, `az containerapp update` takes the same `--scale-rule-*` flags, and a rule you add this way replaces the existing one.

#### Always one replica

With the minimum at 0, the first job after a quiet period waits for KEDA to poll the queue and for a replica to start.
Setting the minimum to 1 keeps one replica running all the time, so a job that arrives is picked up at once. Try it on the
Service Bus app. First see the wait that this removes: when the queue and the replica list are empty, send one job, note the
time, and watch how long it takes until a replica appears and takes the job:

```bash
python send-jobs.py 1
```

Then set the minimum to 1. The portal doesn't support the identity of this scale rule, so change the minimum with the command:

```bash
az containerapp update --name document-worker --resource-group $RESOURCE_GROUP --min-replicas 1
```

Wait longer than five minutes first. The update makes a new revision, and that starts with a replica anyway, also with a
minimum of 0. Then look:

```bash
az containerapp replica list --name document-worker --resource-group $RESOURCE_GROUP --query "[].name" --output tsv
```

The list shows one replica although nothing is waiting in the queue. Send one job with `python send-jobs.py 1` again and read
the log: the replica that was already running takes it. The price is that a replica is charged while it runs, so a minimum of 1
costs money all day, where a minimum of 0 costs money only while there is work. Put it back to 0 when you are done:

```bash
az containerapp update --name document-worker --resource-group $RESOURCE_GROUP --min-replicas 0
```

The choice is cost against a cold start: a minimum of 0 costs nothing while the queue is empty and the first job waits; a
minimum of 1 costs a running replica and the first job does not wait. A scale rule with a minimum of 1 still adds replicas
when the queue grows.

### Scale Azure Container Apps using Azure Storage Queue

The same worker and the same identity, with the jobs in a Storage queue instead. In a new terminal, from this folder, load the
values `setup.sh` wrote and activate the Python environment:

```bash
source .env
source .venv/bin/activate
```

A KEDA scaler exists for many kinds of queue. For an Azure Storage queue the type is `azure-queue`, and the metadata uses
other names for the same ideas. `setup.sh` made a storage account with a queue, `document-jobs`, and gave the identity the
Storage Queue Data Contributor role on the account. That role covers everything the lab does: it reads the queue's length,
receives and deletes messages, and creates the queue. The worker reads that queue when `QUEUE_BACKEND=storage`.

| | Service Bus rule | Storage queue rule |
|---|---|---|
| Scaler type | `azure-servicebus` | `azure-queue` |
| The queue | `queueName` | `queueName` |
| Where it is | `namespace` (the namespace's short name) | `accountName` (the storage account's name) |
| The threshold | `messageCount` | `queueLength` |
| Authentication | `--scale-rule-identity` | `--scale-rule-identity` |

`queueLength` is optional: without it, the scaler uses 5.

Only two names change besides the type. The threshold is `messageCount` for Service Bus and `queueLength` for a Storage
queue: using `queueLength` in a Service Bus rule is a mistake. Create a second app that reads the Storage queue:

```bash
az containerapp create \
  --name document-worker-storage \
  --resource-group $RESOURCE_GROUP \
  --environment $ENVIRONMENT \
  --image $REGISTRY.azurecr.io/document-worker:1.0 \
  --user-assigned $IDENTITY_ID \
  --registry-server $REGISTRY.azurecr.io \
  --registry-identity $IDENTITY_ID \
  --env-vars AZURE_CLIENT_ID=$IDENTITY_CLIENT_ID \
             QUEUE_BACKEND=storage \
             STORAGE_ACCOUNT=$STORAGE_ACCOUNT \
             QUEUE_NAME=$QUEUE_NAME \
             PROCESSING_SECONDS=10 \
  --min-replicas 0 \
  --max-replicas 5 \
  --scale-rule-name storage-queue-length \
  --scale-rule-type azure-queue \
  --scale-rule-metadata "accountName=$STORAGE_ACCOUNT" "queueName=$QUEUE_NAME" "queueLength=10" \
  --scale-rule-identity $IDENTITY_ID
```

It is the same image and the same identity. The environment variables tell the worker which queue to read, and the scale
rule tells KEDA which queue to watch: the two must name the same queue. Fill the Storage queue and watch the second app,
the same way as in the first lab. In the portal, open **Revisions and replicas** of both apps and select **Refresh** now and
then, or use the loop in the terminal:

```bash
python send-jobs-storage.py
while true; do date +%T; az containerapp replica list --name document-worker-storage --resource-group $RESOURCE_GROUP --query "[].name" --output tsv; sleep 15; done
```

The replicas of `document-worker-storage` appear and drop back to zero. If you made the Service Bus app in the lab above, it
does not react: its rule watches a different queue.

## Clean up

```bash
az group delete --name rg-demo-ai200-keda --yes --no-wait
```

The Service Bus namespace and the container registry cost money while they exist, even when the queues are empty and the apps
are at zero replicas. The storage account is charged for what is stored in it and for requests. Replicas are charged while they
run. Delete the group when you are done.

**Coming back later?** `./setup.sh` makes everything both labs start from again. This group is separate from the web app's
(`rg-demo-ai200-aca`), which has its own clean-up.
