# 5A · Azure Service Bus

A user submits a document for summarization. The backend accepts the job, hands it to a worker through a queue, and publishes
an event when the work is done. This section builds that queue with Azure Service Bus: you create it, send jobs, receive and
settle them, deal with the jobs that fail, and publish events to a topic that routes them to different subscribers. There is
no summarization model. The infrastructure is the point, and each script shows one Service Bus behavior.

![What you build in this section: Python scripts send jobs to a Service Bus queue with its dead-letter queue, and publish events to a topic with four subscriptions](images/what-you-build.png)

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
| Queue with duplicate detection | `document-jobs-dedup` |
| Queue with sessions (also the reply queue) | `document-sessions` |
| Queue for requests | `document-requests` |

## Lectures

| Lecture | Files |
|---|---|
| Why queues? Azure Service Bus explained | no files: a concept |
| Create a namespace and queue | the README section below |
| Send a document-processing message using Python | [01-send-job.py](01-send-job.py), [02-send-batch.py](02-send-batch.py) |
| Peek-lock and receive-and-delete | [03-receive-peek-lock.py](03-receive-peek-lock.py), [04-receive-and-delete.py](04-receive-and-delete.py) |
| Complete, abandon, defer and dead-letter | a concept; [05-settle.py](05-settle.py) shows complete, abandon and defer in code |
| Dead-letter failed jobs and replay them | [05-settle.py](05-settle.py), [06-dead-letter.py](06-dead-letter.py), [07-replay-dead-letters.py](07-replay-dead-letters.py) |
| Topics and subscriptions | no files: a concept |
| Route jobs using subscriptions and filters | [08-publish-to-topic.py](08-publish-to-topic.py), [09-receive-from-subscription.py](09-receive-from-subscription.py) |
| Sessions, duplicate detection and claim check | a concept with three short demos: [10-duplicate-detection.py](10-duplicate-detection.py), [11-sessions.py](11-sessions.py), [12-request-reply.py](12-request-reply.py) |

Every script reads its settings from a `.env` file (see [.env.example](.env.example)) and signs in with
`DefaultAzureCredential`: on your machine that is your `az login`. No key or connection string is used.

## Labs

### Create a namespace and queue

A namespace is the container for your queues and topics, and its name becomes the address your code connects to:
`<namespace-name>.servicebus.windows.net`. The name must be unique across Azure, 6 to 50 characters, letters, numbers and
hyphens only, starting with a letter and ending with a letter or number.

The tier is chosen with the namespace. Basic supports queues only. Topics and subscriptions need Standard or Premium, so the
namespace is Standard. Duplicate detection and sessions, which later labs use, need Standard or Premium too: Basic has
neither.

```bash
GROUP=rg-demo-ai200-m5-servicebus
LOCATION=eastus2
NAMESPACE=ai200-sb-$RANDOM$RANDOM

az group create --name $GROUP --location $LOCATION
az servicebus namespace create --resource-group $GROUP --name $NAMESPACE --location $LOCATION --sku Standard
az servicebus queue create --resource-group $GROUP --namespace-name $NAMESPACE --name document-jobs
```

The queue is created with its default settings: no sessions, no duplicate detection, no partitioning. Those three can only be
switched on or off when a queue is created, not afterwards. For duplicate detection you can still change the size of its
window later. A queue with sessions on no longer accepts plain send and receive calls. The Sessions, duplicate detection
and claim check lecture explains them.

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

Two of the queue's settings matter in the next labs. Read them:

```bash
az servicebus queue show --resource-group $GROUP --namespace-name $NAMESPACE --name document-jobs --query "{maxDeliveryCount:maxDeliveryCount, lockDuration:lockDuration}"
```

It prints the two values as JSON. `maxDeliveryCount` is how many times Service Bus delivers a message before it moves it to
the dead-letter queue by itself: 10 by default. `lockDuration` is how long a receiver holds the lock on a message: one
minute by default, at most five. Both can be set when you create the queue (`--max-delivery-count` and `--lock-duration`).

### Send a document-processing message using Python

A message is a body plus labels. The body is the job as JSON, and Service Bus does not read it. The labels sit outside the
body: `message_id` identifies the message, `correlation_id` here names the document, and `application_properties` holds
labels you invent. A receiver, or a filter in the routing lecture, can use them without opening the body.

`message_id` does two jobs later in this section. A queue with duplicate detection on reads it to spot a message that was
sent twice. And in a request-reply exchange, the reply carries the request's `message_id` in its `correlation_id`, so the
requester knows which request the reply answers.

```bash
python 01-send-job.py
python 02-send-batch.py --malformed
```

The first script prints:

```text
Sent message job-101 for doc-001
  body: {"jobId": "job-101", "documentId": "doc-001", "operation": "summarize"}
  application properties: {'operation': 'summarize'}
```

The second sends five more jobs in one call, `job-102` to `job-106`. Two of them are broken, the way a buggy producer might
send them. `job-105` has its operation misspelled (`summarise`). `job-106` has a body that stops in the middle, so it is
not valid JSON. The dead-letter lecture picks both up. Without `--malformed` the script sends only `job-102` to `job-105`.

The queue now holds six jobs. Check the counts again, then peek at them in the portal: open the namespace, then the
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

`03` asks for peek-lock by name (`receive_mode=ServiceBusReceiveMode.PEEK_LOCK`) and waits at most five seconds for a
message (`max_wait_time=5`). The order of the steps is worth knowing, because the other SDKs name the pieces differently:

| Step | Python | .NET |
|---|---|---|
| 1. Create the client | `ServiceBusClient(namespace, credential)` | `ServiceBusClient` |
| 2. Create what reads the queue | `client.get_queue_receiver(queue)` | `client.CreateProcessor(queue)` |
| 3. Register the handlers | the loop body, with `try` and `except` | `ProcessMessageAsync` and `ProcessErrorAsync` |
| 4. Start | the `for message in receiver` loop | `StartProcessingAsync` |

A client on its own never consumes a message: it only holds the connection. Something has to ask the queue for messages.
`SubscriptionClient` is the name of the old, legacy package that did this job. New code uses the client and the processor.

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

Which settlement a worker picks depends on what went wrong:

| What happened | Settlement |
|---|---|
| The job finished. | Complete. |
| A call failed for a moment and a retry can fix it. | Abandon. |
| A service the job needs is down, and the job should wait until it is back. | Defer, and keep the sequence number. |
| The body is not valid JSON, or the operation is one this worker does not know. | Dead-letter, with a reason. |

`05-settle.py` takes one job through three of the four. Think of the job as "summarize this document" and the summarization
API as down. The script abandons the job and receives it again, defers it (the job waits, and the script keeps its sequence
number), and then, as if the API had come back, asks for it by that sequence number and completes it. It prints the
delivery count at each step, so you can see what each settlement does to it. Run it now: `03` and `04` have taken
`job-101` and `job-102`, so it takes `job-103`.

```bash
python 05-settle.py
```

The script prints what this machine saw. Read the delivery count at step 1, at step 2 and after the job comes back from
the deferred state, and compare them. Do not assume a number: the lines on your screen are the answer.

Then read the line after the defer. A normal receive skips the deferred job. If other jobs are waiting, as they are here,
it returns the next one (`job-104`), and the script abandons that job to put it back. If the deferred job were the only one
left, a normal receive would return nothing. That receive counts as one delivery of `job-104`, so its delivery count is
already higher when the next script meets it.

Deferral keeps one job waiting while the other jobs carry on, so use it when one resource a job needs is down. If every job
needs that resource, deferring them all gains nothing.

A normal receive loop never returns a deferred message. The only way back to it is its sequence number, so a worker that
defers a job must store that number somewhere, for example in a database row or in a small "retry" message.

Dead-letter is the next lecture.

### Dead-letter failed jobs and replay them

Some jobs cannot succeed however often you retry them. A worker that does not know an operation, or cannot read a body,
should not abandon the job in a loop. It should dead-letter it, with a reason and a description, so a person can see what
happened. A job that failed for a moment is different: that one is abandoned, and it comes back.

`06-dead-letter.py` is one receive loop with four steps, named in its comments, and four outcomes for a job:

| Step | In the script |
|---|---|
| 1. Create the client | `ServiceBusClient` |
| 2. Create the receiver for the queue | `get_queue_receiver` |
| 3. Register the handlers | the `try` block is the message handler, each `except` is an error handler |
| 4. Start processing | the `for message in receiver` loop |

| Outcome | Settlement |
|---|---|
| The job is valid and the work works. | Complete. |
| The summarization service fails for a moment (`job-104` does this once). | Abandon: the job comes back and is completed on a later delivery. |
| The body is not JSON (`job-106`). | Dead-letter with the reason `MalformedPayload`. |
| The operation is not one the worker knows (`job-105`). | Dead-letter with the reason `UnsupportedOperation`. |

```bash
python 06-dead-letter.py
```

It abandons `job-104` the first time, dead-letters `job-105` and `job-106`, and completes `job-104` when it comes back. The
script prints one line for each of these decisions as it makes them, and the delivery count of each completed job. Look at
the counts: the dead-letter count is now 2.

```bash
az servicebus queue show --resource-group $GROUP --namespace-name $NAMESPACE --name document-jobs --query countDetails
```

Every queue has a dead-letter queue. You do not create it and you cannot delete it, and nothing in it is cleaned up
automatically. Read it with the same receiver, pointed at the sub-queue (`sub_queue=ServiceBusSubQueue.DEAD_LETTER`). In the
portal, Service Bus Explorer has a dead-letter tab for peeking at it. Each dead-lettered message carries its
`dead_letter_reason` and `dead_letter_error_description`: `07` prints both.

Replay means sending the job back to the queue. There is no "move back": you read the dead-lettered message, send a new
message to the queue, and complete the dead-lettered copy so it leaves the dead-letter queue. First fix whatever made the job
fail, or it will land in the dead-letter queue again. A known cause can be fixed; a broken body cannot. So
`07-replay-dead-letters.py` replays only the jobs dead-lettered for `UnsupportedOperation`: it corrects the operation,
sends the job again with the same `message_id`, and completes the dead-lettered copy. For any other reason it prints
`Left in the dead-letter queue` and abandons its copy, which puts it back in the dead-letter queue for a person to look at.

```bash
python 07-replay-dead-letters.py
python 03-receive-peek-lock.py
```

The first command replays `job-105` and leaves `job-106`. The second receives the replayed job and completes it. The
Service Bus Explorer can also resend a dead-lettered message, but it sends a copy and leaves the original in the
dead-letter queue.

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

for SUBSCRIPTION in audit summaries failures completed; do
  az servicebus topic subscription create --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --name $SUBSCRIPTION
done
```

The design rule: one namespace, one topic, and one subscription for each consumer that needs its own copy. A new consumer is
a new subscription, not a new topic and not a new namespace. Two receivers on the same subscription are not two consumers:
they share that subscription's messages and each message goes to only one of them, like two workers on a queue.

A new subscription starts with a default rule that selects every message. `audit` keeps it. For the other three, list the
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

`completed` gets a SQL filter on a system property, and a rule action. In a SQL filter, `sys.Label` is the message's label,
the `subject` in Python, and a plain name such as `operation` is one of your own application properties. The action runs
when the filter matches, and it changes only the copy that lands in this subscription:

```bash
az servicebus topic subscription rule delete --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --subscription-name completed --name '$Default'

az servicebus topic subscription rule create --resource-group $GROUP --namespace-name $NAMESPACE --topic-name $TOPIC --subscription-name completed \
  --name completed-only --filter-type SqlFilter --filter-sql-expression "sys.Label = 'job-completed'" \
  --action-sql-expression "SET user.routedTo = 'completed'"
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

```bash
python 09-receive-from-subscription.py completed
```

| Subscription | Holds |
|---|---|
| `audit` | all four events |
| `summaries` | `job-101` and `job-103` |
| `failures` | `job-103` and `job-104` |
| `completed` | `job-101` and `job-102` |

`job-103` is in two subscriptions: each subscription holds its own copy. `09` also prints each copy's application
properties. The copies in `completed` have an extra property, `routedTo`, set by the rule action. The same events in `audit`
do not have it: the action changed only the copy in `completed`. The printout shows the properties as text; the SDK returns
the names and text values as bytes, and the script decodes them.

Receivers on one subscription compete, as workers on a queue do. To see it, publish the four events again, then start
`python 09-receive-from-subscription.py audit` in two terminals, at about the same time. The split may be uneven, but each
message goes to one terminal only. Reading from different subscriptions is what gives each consumer its own copy.

A topic cannot make "the first driver to accept an order wins". Receivers that share a subscription split its messages, so
one offer would reach only one driver, and a topic has no notion of an offer being "taken". If only one consumer may claim an
offer, the claim is an atomic write to shared state, for example one database row written only if it does not exist yet. The
design stays one namespace, one topic, and one subscription for each consumer that must see the offer, with a filter on each
subscription so it only gets the offers it should.

### Three more queues: duplicate detection, sessions and request-reply

Three behaviors need a queue made for them, because they can only be switched on when the queue is created. Create one
queue for each, and add their names to `.env`:

```bash
az servicebus queue create --resource-group $GROUP --namespace-name $NAMESPACE --name document-jobs-dedup \
  --enable-duplicate-detection true --duplicate-detection-history-time-window PT10M
az servicebus queue create --resource-group $GROUP --namespace-name $NAMESPACE --name document-sessions --enable-session true
az servicebus queue create --resource-group $GROUP --namespace-name $NAMESPACE --name document-requests

printf 'DEDUP_QUEUE_NAME=document-jobs-dedup\nSESSION_QUEUE_NAME=document-sessions\nREQUEST_QUEUE_NAME=document-requests\n' >> .env
```

`PT10M` is a duration in the ISO 8601 form: ten minutes. Ten minutes is also the default window. It can be anything from
20 seconds to 7 days. `document-requests` is a plain queue: the request side of a request-reply exchange does not need
sessions. The reply side does, and `document-sessions` plays that part too.

**Duplicate detection.** The queue remembers the `message_id` of every message it accepted during the window. A message with
an id it has already seen is accepted by the send call and then dropped. It looks only at `message_id`, never at the body.

```bash
python 10-duplicate-detection.py
```

The script sends `job-201` twice with the same `message_id`, then receives: one message arrives, not two. Then it sends
`job-202` and `job-203`, two different ids, and two arrive. Run the script a second time within ten minutes and nothing
arrives: the queue still remembers all three ids, so every send is dropped. The script says so.

What duplicate detection does not do: it catches a producer that sends the same message again, for example after a timeout.
It does not catch a message that Service Bus delivers a second time to a consumer, after the consumer's lock ran out. That is
a redelivery, not a second send, and nothing in the queue can tell it apart. A worker that must not do the same job twice
checks a job id in a store before it starts the work: that is an idempotent worker. A dead-letter process catches the jobs
that fail, and duplicate detection catches the repeated sends: the two settings do different jobs.

**Sessions.** A queue delivers messages in the order they were added, but with several workers competing, the order in
which they finish is not guaranteed. To process related messages in first-in, first-out order, give them a session id. A
receiver accepts one session, holds a lock on it, and gets that session's messages in order. Other workers get other
sessions.

```bash
python 11-sessions.py
```

The script sends three pages of `doc-001` and two pages of `doc-002`, mixed together, and then receives. Each document's
pages arrive in order, one session after the other. It also sends one message with no `session_id`. The queue has sessions
on, so the service refuses it: the script prints the kind of error it got. Sessions give FIFO order for each session id.
They do not remove duplicates, and they do not give one worker the whole queue.

**Request-reply.** A requester sends a message and wants the answer back, not just any answer: its own. The request names
where the reply goes (`reply_to`) and which session of that queue (`reply_to_session_id`). The worker copies the request's
`message_id` into the reply's `correlation_id`, and the `reply_to_session_id` into the reply's `session_id`. The requester
receives only its own session of the reply queue, so many requesters can share one reply queue. If the request was itself sent
in a session, the requester can set `reply_to_session_id` to that same session id, and the reply comes back into it: the
reply's `session_id` is always the request's `reply_to_session_id`.

```bash
python 12-request-reply.py
```

The script plays the requester and the worker in turn, and prints what each does. The last line the requester prints says
that the reply's `correlation_id` matches the request id, `req-001`. The worker also puts a property on the reply, `kind`,
so a receiver can tell a summary from other replies without opening the body.

**Claim check.** A message should be small. When the job is a large file, send the file to Blob Storage and put only its
address in the message. The receiver reads the address from the message and fetches the file. This is a design pattern, not
a Service Bus setting, so there is no script for it.

**Service Bus and Event Grid.** A Service Bus queue can also raise an event on Event Grid when messages arrive and no one is
listening, so that a function can wake up and read them. That needs a Premium namespace. Setting it up needs the Contributor
role on the namespace, and the function that reads the messages needs the Azure Service Bus Data Receiver role. The Event
Grid section covers the subscription side.

### Teaching checkpoints: delivery, routing, and repair

- In the Python receiver, JSON syntax and job structure are validated separately; `MalformedPayload` is used for either invalid syntax or unusable job fields. The replay script corrects only the known `summarise` typo. An arbitrary unsupported operation is not safe to silently change. The two original failure fixtures and the expected two dead-letter records are unchanged.
- Processor-based SDKs (for example modern .NET) create the client, create a queue/subscription processor, attach message and error handlers, then start processing. Python's explicit receiver loop is an equivalent teaching pattern, not a literal processor API.
- Deferral requires remembering the broker-assigned sequence number and explicitly retrieving it; no deferral timer returns it to normal receiving. Duplicate detection is about repeated sends within a finite history window, not redeliveries. Replaying into a duplicate-detecting entity requires deliberate message-ID handling.
- Independent consumers need independent topic subscriptions. If more than one consumer may accept the same offer, use an atomic conditional claim in a durable shared store; different filtered subscriptions alone cannot enforce a single winner.
- The Standard namespace is sufficient for these labs. Event Grid integration as a **source** needs a Premium namespace, management permission on the namespace, and Data Receiver access for a worker that later reads the actual messages.

References: [Prevent message loss and duplicate processing](https://learn.microsoft.com/azure/service-bus-messaging/service-bus-message-loss-and-duplicates), [Message deferral](https://learn.microsoft.com/azure/service-bus-messaging/message-deferral), [Event Grid integration](https://learn.microsoft.com/azure/service-bus-messaging/service-bus-to-event-grid-integration-concept).

## Clean up

```bash
az group delete --name rg-demo-ai200-m5-servicebus --yes --no-wait
```

A Standard namespace is billed while it exists, and each send, receive and delete is billed too. Delete the group when you
are done. Current prices are on the [Service Bus pricing page](https://azure.microsoft.com/pricing/details/service-bus/).
