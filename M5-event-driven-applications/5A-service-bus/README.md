# 5A · Azure Service Bus

A user submits a document for summarization. The backend accepts the job, hands it to a worker through a queue, and publishes
an event when the work is done. This section builds that queue with Azure Service Bus: you create it, send jobs, receive and
settle them, deal with the jobs that fail, and publish events to a topic that routes them to different subscribers. There is
no summarization model. The infrastructure is the point, and each script shows one Service Bus behavior.

A job is a small JSON message:

```json
{"jobId": "job-101", "documentId": "doc-001", "operation": "summarize"}
```

## Starting state

Nothing exists in Azure yet. The lectures create the namespace, the queue, the topic and its subscriptions.

You need an Azure subscription, the Azure CLI signed in with `az login`, Python 3.13, and the right to assign roles on the
namespace you create. That takes the User Access Administrator role, or another role that includes the
`Microsoft.Authorization/roleAssignments/write` action.

Set up Python once:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The names used in this section:

| What | Name |
|---|---|
| Resource group | `rg-demo-ai200-m5-servicebus` |
| Queue | `document-jobs` |
| Topic | `document-events` |

## Lectures

| Lecture | Files |
|---|---|
| Why queues? Azure Service Bus explained | no files: a concept |
| Create a namespace and queue | the README section below |
| Send a document-processing message using Python | [01-send-job.py](01-send-job.py), [02-send-batch.py](02-send-batch.py) |
| Peek-lock and receive-and-delete | [03-receive-peek-lock.py](03-receive-peek-lock.py), [04-receive-and-delete.py](04-receive-and-delete.py) |
| Complete, abandon, defer and dead-letter | a concept; [05-settle.py](05-settle.py) shows complete, abandon and defer in code |
| Dead-letter failed jobs and replay them | [06-dead-letter.py](06-dead-letter.py), [07-replay-dead-letters.py](07-replay-dead-letters.py) |
| Topics and subscriptions | no files: a concept |
| Route jobs using subscriptions and filters | [08-publish-to-topic.py](08-publish-to-topic.py), [09-receive-from-subscription.py](09-receive-from-subscription.py) |
| Sessions, duplicate detection and claim check | no files: a concept |

Every script reads its settings from a `.env` file (see [.env.example](.env.example)) and signs in with
`DefaultAzureCredential`: on your machine that is your `az login`. No key or connection string is used.

## Labs

### Create a namespace and queue

A namespace is the container for your queues and topics, and its name becomes the address your code connects to:
`<namespace-name>.servicebus.windows.net`. The name must be unique across Azure, 6 to 50 characters, letters, numbers and
hyphens only, starting with a letter and ending with a letter or number.

The tier is chosen with the namespace. Basic supports queues only. Topics and subscriptions need Standard or Premium, so the
namespace is Standard.

```bash
GROUP=rg-demo-ai200-m5-servicebus
LOCATION=eastus2
NAMESPACE=ai200-sb-$RANDOM$RANDOM

az group create --name $GROUP --location $LOCATION
az servicebus namespace create --resource-group $GROUP --name $NAMESPACE --location $LOCATION --sku Standard
az servicebus queue create --resource-group $GROUP --namespace-name $NAMESPACE --name document-jobs
```

The queue is created with its default settings: no sessions, no duplicate detection, no partitioning. Those three can only be
chosen when a queue is created, and a queue with sessions on no longer accepts plain send and receive calls. The Sessions,
duplicate detection and claim check lecture explains them.

Creating a namespace is a management action. Sending and receiving are data actions, and need a Service Bus data role. Give
yourself the sender and receiver roles on the namespace:

```bash
NAMESPACE_ID=$(az servicebus namespace show --resource-group $GROUP --name $NAMESPACE --query id --output tsv)
USER_ID=$(az ad signed-in-user show --query id --output tsv)

for ROLE in "Azure Service Bus Data Sender" "Azure Service Bus Data Receiver"; do
  az role assignment create --assignee-object-id $USER_ID --assignee-principal-type User --role "$ROLE" --scope $NAMESPACE_ID
done
```

`Azure Service Bus Data Owner` gives both in one role, plus full access to topics, subscriptions and filters. Role assignments
take a few minutes to propagate: if the first script says you are not authorized, wait and run it again.

An app running in Azure uses its managed identity instead of your user. You give that identity the same roles with the same
command, using the identity's object ID in `--assignee-object-id` and `ServicePrincipal` in `--assignee-principal-type`.

Write the settings the scripts read:

```bash
printf 'SERVICEBUS_FULLY_QUALIFIED_NAMESPACE=%s.servicebus.windows.net\nQUEUE_NAME=document-jobs\nTOPIC_NAME=document-events\n' $NAMESPACE > .env
```

Check the empty queue. The counts are all zero:

```bash
az servicebus queue show --resource-group $GROUP --namespace-name $NAMESPACE --name document-jobs --query countDetails
```

### Send a document-processing message using Python

A message is a body plus labels. The body is the job as JSON, and Service Bus does not read it. The labels sit outside the
body: `message_id` identifies the message, `correlation_id` here names the document, and `application_properties` holds
labels you invent. A receiver, or a filter in the routing lecture, can use them without opening the body.

```bash
python 01-send-job.py
python 02-send-batch.py
```

The first script prints:

```text
Sent message job-101 for doc-001
  body: {"jobId": "job-101", "documentId": "doc-001", "operation": "summarize"}
  application properties: {'operation': 'summarize'}
```

The second sends four more jobs in one call, `job-102` to `job-105`. The last one has its operation misspelled
(`summarise`), the way a buggy producer might send it. The dead-letter lecture picks it up.

The queue now holds five jobs. Check the counts again, then peek at them in the portal: open the namespace, then the
queue, then Service Bus Explorer. Peek is not destructive: the messages stay in the queue.

```bash
az servicebus queue show --resource-group $GROUP --namespace-name $NAMESPACE --name document-jobs --query countDetails
```

### Peek-lock and receive-and-delete

Peek-lock is the default way to receive. The broker locks the message for your receiver and hands it over. The message leaves
the queue only when you complete it. The lock lasts one minute by default and at most five. If you never complete the message,
the lock runs out and the message becomes available again, with its delivery count increased.

```bash
python 03-receive-peek-lock.py
```

The script prints the job, its delivery count and when its lock runs out, then completes it. Try it the other way: comment
out the `complete_message` line, run the script, wait for the lock to run out, and run it again. The same job comes back with
a higher delivery count.

Receive-and-delete skips the lock. The message is removed as soon as it is received, so a crash after the receive loses the
job. It needs fewer operations than peek-lock, and it suits messages that are cheap to lose.

```bash
python 04-receive-and-delete.py
```

This lab hands the jobs out in the order they were sent. A queue typically delivers messages in the order they were added, so
`03` takes `job-101` and `04` takes `job-102`. If `job-105` ever gets consumed early, send it again with `02-send-batch.py`.

### Complete, abandon, defer and dead-letter

This lecture is a concept. A receiver settles every message it locks, in one of four ways:

| Settlement | What it tells Service Bus | What happens to the message |
|---|---|---|
| Complete | The job is done. | It is removed from the queue. |
| Abandon | I could not do it right now. | The lock is released and it comes back, with its delivery count increased. |
| Defer | Set it aside. | It stays in the queue but a normal receive no longer returns it. You ask for it by its sequence number. |
| Dead-letter | This can never succeed. | It moves to the queue's dead-letter queue, with a reason. |

Service Bus also dead-letters a message by itself after it has been delivered too many times. That limit is the queue's max
delivery count, 10 by default (`--max-delivery-count` on `az servicebus queue create`).

`05-settle.py` takes one job through three of the four: it abandons it, receives it again and defers it, and then asks for it
by sequence number and completes it.

```bash
python 05-settle.py
```

Dead-letter is the next lecture.

### Dead-letter failed jobs and replay them

Some jobs cannot succeed however often you retry them. A worker that does not know an operation should not abandon the job
in a loop. It should dead-letter it, with a reason and a description, so a person can see what happened.

`06-dead-letter.py` is the worker. It completes jobs whose operation it knows and dead-letters the others:

```bash
python 06-dead-letter.py
```

It completes `job-104` and dead-letters `job-105` (the misspelled operation) with the reason `UnsupportedOperation`. Look at
the counts: the dead-letter count is now 1.

```bash
az servicebus queue show --resource-group $GROUP --namespace-name $NAMESPACE --name document-jobs --query countDetails
```

Every queue has a dead-letter queue. You do not create it and you cannot delete it, and nothing in it is cleaned up
automatically. Read it with the same receiver, pointed at the sub-queue (`sub_queue=ServiceBusSubQueue.DEAD_LETTER`). In the
portal, Service Bus Explorer has a dead-letter tab for peeking at it.

Replay means sending the job back to the queue. There is no "move back": you read the dead-lettered message, send a new
message to the queue, and complete the dead-lettered copy so it leaves the dead-letter queue. First fix whatever made the job
fail, or it will land in the dead-letter queue again. `07-replay-dead-letters.py` corrects the operation and replays:

```bash
python 07-replay-dead-letters.py
python 03-receive-peek-lock.py
```

The second command receives the replayed job and completes it. The Service Bus Explorer can also resend a dead-lettered
message, but it sends a copy and leaves the original in the dead-letter queue.

The replayed message keeps the job's `message_id`. That is safe here because this queue has no duplicate detection. On a queue
with it, a message sent again with the same id inside the detection window is accepted and then dropped. The Sessions,
duplicate detection and claim check lecture covers it.

### Route jobs using subscriptions and filters

When a job finishes, several services may care: an audit log wants every event, one service wants only the summaries, and an
alerting service wants only the failures. A queue gives each message to one receiver. A topic gives a copy of each message to
every subscription that selects it.

Create the topic and three subscriptions (use the same `GROUP` and `NAMESPACE` as before; set them again in a new terminal):

```bash
TOPIC=document-events

az servicebus topic create --resource-group $GROUP --namespace-name $NAMESPACE --name $TOPIC

for SUBSCRIPTION in audit summaries failures; do
  az servicebus topic subscription create --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --name $SUBSCRIPTION
done
```

A new subscription starts with a default rule that selects every message. `audit` keeps it. For the other two, list the
rules to see the default rule's name, delete it, and add a filter:

```bash
az servicebus topic subscription rule list --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --subscription-name summaries --query "[].name"
```

`summaries` gets a SQL filter. The broker evaluates it against the message's application properties, so `operation` is the
property that `08-publish-to-topic.py` sets:

```bash
az servicebus topic subscription rule delete --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --subscription-name summaries --name '$Default'

az servicebus topic subscription rule create --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --subscription-name summaries \
  --name summarize-only --filter-sql-expression "operation = 'summarize'"
```

`failures` gets a correlation filter, which matches on equality only and is cheaper to evaluate than a SQL filter. It matches
the message's label. The Python SDK calls the label `subject`, and `08-publish-to-topic.py` sets it to `job-failed` or
`job-completed`:

```bash
az servicebus topic subscription rule delete --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --subscription-name failures --name '$Default'

az servicebus topic subscription rule create --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --subscription-name failures \
  --name failed-only --filter-type CorrelationFilter --label job-failed
```

Filters read the message's properties. They cannot look inside the body, which is why the script puts `operation` and the
subject on the outside.

Publish four events, two of them for failed jobs, then read what each subscription received:

```bash
python 08-publish-to-topic.py
python 09-receive-from-subscription.py audit
python 09-receive-from-subscription.py summaries
python 09-receive-from-subscription.py failures
```

`audit` holds all four events, `summaries` holds `job-101` and `job-103`, and `failures` holds `job-103` and `job-104`.
`job-103` is in two subscriptions: each subscription holds its own copy.

## Clean up

```bash
az group delete --name rg-demo-ai200-m5-servicebus --yes --no-wait
```

A Standard namespace is billed while it exists, and each send, receive and delete is billed too. Delete the group when you
are done. Current prices are on the [Service Bus pricing page](https://azure.microsoft.com/pricing/details/service-bus/).
