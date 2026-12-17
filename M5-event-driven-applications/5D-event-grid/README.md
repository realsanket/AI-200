# 5D · Azure Event Grid

When a document finishes processing, other parts of a system want to know: one updates a status page, another sends a
notification, another archives the result. This section uses Azure Event Grid to announce `Document.Processed` and
`Document.Failed` events to whoever listens, without the processor knowing who that is. You publish events to a custom topic
from Python, deliver them to a function, filter which ones arrive, and watch what happens when the function fails.

![What you build in this section: events published to a custom topic and a storage system topic, delivered to a function, with undelivered events dead-lettered to a blob container](images/what-you-build.png)

An event in this section describes a finished job. Its subject says which document it is about, and its data holds the job:

```json
{"jobId": "job-101", "documentId": "doc-001", "status": "succeeded"}
```

## Starting state

Azure Functions are taught in their own section, so this one starts with a function app that exists but has no functions in it.
`setup.sh` makes the supporting resources in the resource group `rg-demo-ai200-m5-eventgrid`:

| What | Name | Why |
|---|---|---|
| Storage account | `stai200ev<random>` | holds the function app's files, and the dead-letter container |
| Blob container | `deadletters` | where Event Grid puts events it could not deliver |
| Blob container | `uploads` | where you upload a file to raise a blob-created event |
| Function app on Flex Consumption (Python 3.13), no functions | `func-ai200-eg-<random>` | the handler you deploy in the first lab |
| A role for you | Storage Blob Data Contributor on the storage account | so you can list and read dead-lettered events, and upload a blob, from the CLI |

`setup.sh` also registers the `Microsoft.EventGrid` resource provider, which a subscription needs before it can use Event Grid.
The first lab shows that step by itself. `setup.sh` makes no topic and no subscription: those are what this section teaches.

You need:

- an Azure subscription, and the Azure CLI signed in as a user with `az login`
- permission to create role assignments (for example the Owner role on the resource group)
- [Azure Functions Core Tools](https://learn.microsoft.com/azure/azure-functions/functions-run-local) version 4 (`func`)
- Python 3.13
- the basics of Azure Functions: a function app, and deploying to it with `func azure functionapp publish` (taught in its own section)

```bash
az login
./setup.sh
set -a; source .env; set +a
```

`setup.sh` takes optional arguments, `./setup.sh [resource-group] [location]`, and writes the names it made to `.env`. The
`set -a; source .env; set +a` line loads them into your shell for the commands below; the Python scripts read `.env` too.

## Lectures

| Lecture | Files |
|---|---|
| Events versus messages: Event Grid explained | a concept: [Events versus messages](#events-versus-messages-event-grid-explained) |
| System topics and custom topics | a concept: [System topics and custom topics](#system-topics-and-custom-topics) |
| Create an Event Grid trigger and subscription | [Create an Event Grid trigger and subscription](#create-an-event-grid-trigger-and-subscription), [functions/eventgrid-trigger/](functions/eventgrid-trigger/), [setup.sh](setup.sh) |
| Publish custom document-processing events from Python | [Publish custom document-processing events from Python](#publish-custom-document-processing-events-from-python), [01-publish-events.py](01-publish-events.py), [03-publish-with-sas.py](03-publish-with-sas.py) |
| Filter events by type, subject and properties | [Filter events by type, subject and properties](#filter-events-by-type-subject-and-properties), [02-publish-for-filters.py](02-publish-for-filters.py) |
| Event delivery, retries and dead-lettering | a concept: [Event delivery, retries and dead-lettering](#event-delivery-retries-and-dead-lettering) |
| Troubleshoot a failing event handler | [Troubleshoot a failing event handler](#troubleshoot-a-failing-event-handler), [01-publish-events.py](01-publish-events.py), [functions/eventgrid-trigger/](functions/eventgrid-trigger/) |

### Events versus messages: Event Grid explained

An event says that something happened: a blob arrived, a document finished. The publisher does not care who listens. Several
handlers can react to the same event, and nothing is owed to anyone. A message asks for work: one consumer owns it and must
settle it, as in the Service Bus section. Event Grid delivers events. Service Bus carries messages.

The two can meet. Service Bus can raise an event on Event Grid when messages are waiting in a queue or subscription and
nothing is listening for them (the event type is `Microsoft.ServiceBus.ActiveMessagesAvailableWithNoListeners`), so that a
function wakes up and reads the queue. The event carries the news, and the message carries the work. Setting that up has
three requirements, and the exam asks for them:

| What | The requirement |
|---|---|
| The namespace tier | Premium. A Standard namespace cannot raise these events. |
| Setting up the integration | The Contributor role on the Service Bus namespace. |
| The function that reads the messages | The **Azure Service Bus Data Receiver** role. Receiving is a data action. The Data Sender role only lets a client send. |

This section does not build the bridge: a Premium namespace costs money, and the facts are all there is to know.

### System topics and custom topics

Events reach Event Grid through four kinds of source:

| Kind | Who publishes | Example |
|---|---|---|
| System topic | An Azure service, on its own. | A storage account raises `Microsoft.Storage.BlobCreated`. |
| Custom topic | Your own application. | `Document.Processed` from this section. |
| Partner topic | A software-as-a-service partner. | A partner's events appear in your subscription. |
| Event domain | Your own application, to many topics under one endpoint. | One topic for each customer. |

Match the source to the kind: an Azure service raising an event is a system topic, your own code publishing is a custom
topic, a partner publishing is a partner topic. A system topic is made for an Azure resource that already publishes events,
so the topic types are the Azure services that do:

```bash
az eventgrid topic-type list --query "[].name" --output tsv
```

The output includes `Microsoft.Storage.StorageAccounts` and `Microsoft.Resources.ResourceGroups`. You do not create the
event source for these topics; you subscribe to events the service already raises. A custom topic is the opposite: your own
code publishes to it. The next lab creates one, and a system topic too.

One limit decides which kind to choose: **a topic holds at most 500 event subscriptions**. That holds for a system topic, a
custom topic and a partner topic, and it cannot be raised. A design that gives each of 600 customers a subscription on one
custom topic stops at customer 501. An event domain holds up to 100,000 topics, and every domain topic has its own
subscriptions, so the same 600 customers fit as 600 domain topics under one domain. The design that scales is one event
domain with a domain topic for each customer, not one topic with a subscription for each. Both commands below show it; do not
run them, because this section does not need a domain:

```bash
az eventgrid domain create --resource-group "$RESOURCE_GROUP" --name "domain-ai200-docs-$NAME_SUFFIX" --location "$LOCATION"
az eventgrid domain topic create --resource-group "$RESOURCE_GROUP" --domain-name "domain-ai200-docs-$NAME_SUFFIX" --name customer-001
```

### Create an Event Grid trigger and subscription

[`functions/eventgrid-trigger/function_app.py`](functions/eventgrid-trigger/function_app.py) is the handler.
`@app.event_grid_trigger(arg_name="event")` makes `process_document_event` run once for each event Event Grid delivers, and
`event` is a `func.EventGridEvent`: `event.event_type`, `event.subject`, `event.id`, and `event.get_json()` for the data. The
function logs those four, and raises an error when the data has `failOnPurpose` set, so you can make a delivery fail on demand
in the last lab. Event Grid delivers events in an array and calls the function once for each element.

Deploy it to the empty function app. This function app takes no settings of its own: an Event Grid trigger is called by Event
Grid over HTTPS, and Azure sets up the call when you create the subscription below.

```bash
cd functions/eventgrid-trigger
func azure functionapp publish "$FUNCTION_APP"
cd ../..
```

The command ends with `Deployment successful.` and lists the function it found.

Now the Event Grid part. Three things happen, in this order: register the Event Grid resource provider, create the custom
topic, then create the event subscription. A subscription can use Event Grid only once the provider is registered, and a
subscription needs a topic to subscribe to.

**Step 1: register the provider.** `setup.sh` did this already. Run it again to see the step by itself, and check that it
finished:

```bash
az provider register --namespace Microsoft.EventGrid
az provider show --namespace Microsoft.EventGrid --query registrationState --output tsv
```

The second command prints `Registered` when the provider is ready. If it prints anything else, run it again after a moment.

**Step 2: create the custom topic.** A new topic accepts events in the Event Grid event schema unless you choose another with
`--input-schema`, and this section uses that default:

```bash
TOPIC_NAME="topic-ai200-docs-$NAME_SUFFIX"
az eventgrid topic create --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --location "$LOCATION"
TOPIC_ID="$(az eventgrid topic show --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --query id --output tsv)"
```

**Step 3: create the event subscription.** A subscription tells Event Grid where to deliver a topic's events. For a function,
the endpoint is the function's resource id. Read it, then create the subscription with `--endpoint-type azurefunction`:

```bash
FUNCTION_ID="$(az functionapp function show --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --function-name process_document_event --query id --output tsv)"

az eventgrid event-subscription create --name documents-to-function \
  --source-resource-id "$TOPIC_ID" --endpoint "$FUNCTION_ID" --endpoint-type azurefunction
```

The command prints the subscription as JSON, with `provisioningState` set to `Succeeded` when it is ready. The function now
receives everything published to the topic. The next lab publishes to it.

#### The validation handshake

Something happened before the command finished. For a webhook endpoint, Event Grid first sends a validation event to the
endpoint, to check that it is the endpoint that was meant and that it wants these events. The event has the type
`Microsoft.EventGrid.SubscriptionValidationEvent`, and its data holds a `validationCode`. The endpoint proves it by answering
with that code, as JSON, in a property called `validationResponse`. The answer must be `HTTP 200 OK` (202 Accepted is not
accepted as a validation answer) and must arrive within 30 seconds.

A function with an Event Grid trigger does this for you: Azure answers the validation event on its behalf, which is why this
function has no code for it. Any other web endpoint has to do it itself. The `webhook` function in
[`function_app.py`](functions/eventgrid-trigger/function_app.py) is the same handler as a plain HTTP endpoint, and its first
branch is the handshake:

```python
if event["eventType"] == "Microsoft.EventGrid.SubscriptionValidationEvent":
    code = event["data"]["validationCode"]
    return func.HttpResponse(json.dumps({"validationResponse": code}), mimetype="application/json")
```

The troubleshooting lab subscribes it, with `--endpoint-type webhook`.

#### A second source: a blob

So far the events come from your own code, through a custom topic. A storage account can raise events by itself, through a
system topic. Create one for the storage account, then subscribe the same function to its blob-created events:

```bash
STORAGE_ID="$(az storage account show --resource-group "$RESOURCE_GROUP" --name "$STORAGE_ACCOUNT" --query id --output tsv)"

az eventgrid system-topic create --resource-group "$RESOURCE_GROUP" --name st-ai200-docs \
  --source "$STORAGE_ID" --topic-type Microsoft.Storage.StorageAccounts --location "$LOCATION"

az eventgrid system-topic event-subscription create --resource-group "$RESOURCE_GROUP" --system-topic-name st-ai200-docs \
  --name blob-created --endpoint-type azurefunction --endpoint "$FUNCTION_ID" \
  --included-event-types Microsoft.Storage.BlobCreated \
  --subject-begins-with /blobServices/default/containers/$UPLOAD_CONTAINER/
```

The system topic is created where its storage account is, so `--location` is the account's region. The subject filter is
not decoration: the dead-letter container is in the same storage account, and without the filter every dead-letter blob
would raise another blob-created event. Now upload a file to the `uploads` container:

```bash
printf 'a test document' > test.pdf
az storage blob upload --account-name "$STORAGE_ACCOUNT" --container-name "$UPLOAD_CONTAINER" \
  --name test.pdf --file test.pdf --auth-mode login
rm test.pdf
```

Open the function's **Invocations** as before. A new invocation has the event type `Microsoft.Storage.BlobCreated` and a
subject that ends in `blobs/test.pdf`:

```
Microsoft.Storage.BlobCreated | /blobServices/default/containers/uploads/blobs/test.pdf | <id> | {...}
```

This is the answer to "a blob upload must start processing at once, without polling": an Event Grid trigger on the
blob-created event. The same function handles both sources, because it only reads fields that every event has and looks up
`failOnPurpose` with `.get`: a blob event has no such field.

### Publish custom document-processing events from Python

A publisher needs the topic's endpoint, the `EventGrid Data Sender` role, and a client. Get the endpoint and put it where the
scripts read it:

```bash
az eventgrid topic show --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --query endpoint --output tsv
```

The endpoint looks like `https://<topic-name>.<region>-1.eventgrid.azure.net/api/events`. Add it as a last line to the `.env`
that `setup.sh` wrote (`.env.example` shows the shape):

```
EVENTGRID_TOPIC_ENDPOINT=<the endpoint>
```

The scripts sign in with `DefaultAzureCredential`, which picks up your `az login`. Give yourself permission to send to the topic:

```bash
az role assignment create --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --role "EventGrid Data Sender" --scope "$TOPIC_ID"
```

A new role assignment can take some minutes to apply; if the script answers with a 403 error, wait and run it again. Then set
up Python and publish:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python 01-publish-events.py
```

[`01-publish-events.py`](01-publish-events.py) builds an `EventGridEvent` for a finished job: subject `documents/doc-001`, event
type `Document.Processed`, and the job as data. It sends it with `EventGridPublisherClient.send` and prints what it sent:

```
Sent Document.Processed for documents/doc-001 (event id <id>): {'jobId': 'job-101', 'documentId': 'doc-001', 'status': 'succeeded'}
```

The script returns as soon as Event Grid has accepted the event; delivery to the function happens after. To see the delivery,
open the function app in the portal, then the function `process_document_event`, then **Invocations** (its logs are in
Application Insights, which setup created with the app). Each invocation shows its log line:
`Document.Processed | documents/doc-001 | <id> | {'jobId': 'job-101', ...}`. The invocation list is not instant; refresh it after a short wait.

#### Other ways to publish: a key or a SAS token

The script signs in as you, with a Microsoft Entra identity and the `EventGrid Data Sender` role. That is the way to choose.
A topic can also be published to with its access key, sent in the `aeg-sas-key` header, or with a shared access signature
(SAS) token, sent in the `aeg-sas-token` header. A SAS token is a string made from the topic's key, in the form
`r={resource}&e={expiry}&s={signature}`: the topic it is for, an expiry time in UTC, and a signature over both. A publisher
can hold a token that stops working after a time, without ever holding the key.

The expiry belongs to the token. When it passes, the publisher can no longer publish. It does not make events expire: an
event that was published lives as long as the subscription's time to live allows, which is `--event-ttl`, covered below.

[`03-publish-with-sas.py`](03-publish-with-sas.py) makes a token that lasts five minutes and publishes one event with it. It
reads the topic's key from the environment, not from `.env`, so that the key is not in a file. Use the key only for this
demonstration:

```bash
EVENTGRID_TOPIC_KEY="$(az eventgrid topic key list --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --query key1 --output tsv)" \
  python 03-publish-with-sas.py
```

```
SAS token made. It expires at <five minutes from now, in UTC>
Sent Document.Processed for documents/doc-001 with the token (event id <id>)
```

### Filter events by type, subject and properties

Without a filter a subscription receives every event on its topic. Filters narrow that down at the subscription, so the
publisher never changes. Publish five events that differ in type, subject and data:

```bash
python 02-publish-for-filters.py
```

```
Document.Processed   documents/doc-001    {'jobId': 'job-101', 'documentId': 'doc-001', 'pages': 10, 'fileType': 'pdf', 'reviewed': True}
Document.Processed   documents/doc-002    {'jobId': 'job-102', 'documentId': 'doc-002', 'pages': 40, 'fileType': 'pdf', 'reviewed': True}
Document.Failed      documents/doc-003    {'jobId': 'job-103', 'documentId': 'doc-003', 'reason': 'unreadable file', 'fileType': 'docx'}
Document.Processed   archive/doc-004      {'jobId': 'job-104', 'documentId': 'doc-004', 'pages': 25, 'fileType': 'pdf', 'reviewed': False}
Document.Failed      archive/doc-005      {'jobId': 'job-105', 'documentId': 'doc-005', 'reason': 'file too large', 'fileType': 'docx'}
```

Each event has a number (`pages`), a string (`fileType`) and, on the processed events, a true boolean (`reviewed`). The subscription
from the first lab has no filter, so the function receives all five. To try a filter, delete the subscription and create it
again with the filter's flags, so that no filter from a previous step is left behind. This small function does both. Run the
publisher after each one, and check **Invocations** (or the function's logs) for which events arrived:

```bash
STORAGE_ID="$(az storage account show --resource-group "$RESOURCE_GROUP" --name "$STORAGE_ACCOUNT" --query id --output tsv)"

resubscribe() {
  az eventgrid event-subscription delete --name documents-to-function --source-resource-id "$TOPIC_ID"
  az eventgrid event-subscription create --name documents-to-function \
    --source-resource-id "$TOPIC_ID" --endpoint "$FUNCTION_ID" --endpoint-type azurefunction "$@"
}
```

Seven subscriptions, one after the other. Each row is what you give `resubscribe`, then `python 02-publish-for-filters.py`:

| Flags | Events delivered |
|---|---|
| `--included-event-types Document.Failed` | doc-003, doc-005 |
| `--subject-begins-with documents/` | doc-001, doc-002, doc-003 |
| `--advanced-filter data.pages NumberGreaterThan 10` | doc-002, doc-004 |
| `--advanced-filter data.fileType StringIn pdf` | doc-001, doc-002, doc-004 |
| `--advanced-filter data.fileType StringIn pdf docx` | all five |
| `--advanced-filter data.pages NumberGreaterThan 10 --advanced-filter data.reviewed BoolEquals true` | doc-002 |
| `--subject-begins-with documents/ --advanced-filter data.fileType StringIn pdf --max-delivery-attempts 3 --deadletter-endpoint "$STORAGE_ID/blobServices/default/containers/$DEADLETTER_CONTAINER"` | doc-001, doc-002 |

For example, the third row:

```bash
resubscribe --advanced-filter data.pages NumberGreaterThan 10
python 02-publish-for-filters.py
```

Read the rows against the events:

- **Type and subject** filters are flags of their own: `--included-event-types`, `--subject-begins-with` and
  `--subject-ends-with`. Subject filters match the start or the end of the subject.
- **`NumberGreaterThan 10` leaves out doc-001.** It has exactly 10 pages, and "greater than" does not include the value
  itself. Events 3 and 5 have no `pages` at all, so they do not match either. An event that does not match is not delivered,
  and it is not an error.
- **An advanced filter is a key, an operator and one or more values**: a number operator for `pages`, a string operator
  (`StringIn`) for `fileType`, a boolean operator (`BoolEquals`) for `reviewed`. String comparisons are not case-sensitive.
- **Several values in one filter are ORed.** `StringIn pdf docx` means "pdf or docx", and every event has one of the two.
- **Several advanced filters are ANDed.** The sixth row asks for more than 10 pages and a reviewed document, and only doc-002
  is both. A subscription can have up to 25 advanced filters, and up to 25 filter values across all of them.
- **The last row combines three things** on one subscription: a subject filter, an advanced filter, and delivery settings
  (a dead-letter destination and a limit on attempts). A subscription can carry all of them at once.

### Event delivery, retries and dead-lettering

When a handler does not accept an event, Event Grid does not give up at once. A delivery counts as a success only if the
endpoint answers 200, 201, 202, 203 or 204. Anything else is a failure, and Event Grid retries on a schedule that gets slower:
after 10 seconds, 30 seconds, 1 minute, 5 minutes, 10 minutes, 30 minutes, 1 hour, 3 hours, 6 hours, and then every 12
hours up to 24 hours. It adds a little randomness, so the times are approximate. The retries stop at the first of two limits,
both set on the subscription:

| Setting | What it limits | Range | Default |
|---|---|---|---|
| `--max-delivery-attempts` | How many times Event Grid tries. | 1 to 30 | 30 |
| `--event-ttl` | How many minutes the event stays eligible for delivery: its time to live. | 1 to 1440 | 1440 |

Whichever limit is reached first ends the retries. After that, the event is either dropped or, if the subscription has a
**dead-letter destination**, stored there as a blob. With no destination, the event is simply lost: nothing is dead-lettered
by default.

Some errors are not retried at all. A `400 Bad Request` or `413 Request Entity Too Large` answer says that delivering the event
can never succeed, and Event Grid schedules the event for dead-lettering at once. For a webhook, `401` and `403` are not
retried either, and for an Azure resource such as a function, `403`. The dead-letter blob is written about five minutes
after the last delivery attempt, not at the moment Event Grid gives up.

Each question about delivery points at one setting:

| The question | The setting |
|---|---|
| Where do the events that could not be delivered go? | The dead-letter destination (`--deadletter-endpoint`), a container in a storage account. |
| How many times does Event Grid try? | The maximum delivery attempts. |
| How long does an event live before it is dropped? | The event time to live. This is the subscription's expiry for an event, not a SAS token's. |

### Troubleshoot a failing event handler

When the handler raises an error, Event Grid treats it as a failed delivery. It tries again on a schedule that gets
slower, and when it gives up it either drops the event or, if you set a dead-letter location, stores it there. Set both limits
and the dead-letter location on the subscription. `--max-delivery-attempts` is how many tries Event Grid makes, and
`--event-ttl` is how many minutes it keeps trying; whichever limit is reached first ends the retries.

```bash
STORAGE_ID="$(az storage account show --resource-group "$RESOURCE_GROUP" --name "$STORAGE_ACCOUNT" --query id --output tsv)"

az eventgrid event-subscription delete --name documents-to-function --source-resource-id "$TOPIC_ID"
az eventgrid event-subscription create --name documents-to-function \
  --source-resource-id "$TOPIC_ID" --endpoint "$FUNCTION_ID" --endpoint-type azurefunction \
  --max-delivery-attempts 3 --event-ttl 5 \
  --deadletter-endpoint "$STORAGE_ID/blobServices/default/containers/$DEADLETTER_CONTAINER"
```

Publish an event that the handler is built to fail on, and one that it is not:

```bash
python 01-publish-events.py --fail
python 01-publish-events.py
```

Where to look, in the order things happen:

1. **The function's Invocations.** In the portal, open the function app, the function `process_document_event`, then
   **Invocations**. The failing event shows up several times, each marked as failed, with the error
   `Failing on purpose for event <id>`. The ordinary event shows up once and succeeds.
2. **The topic's metrics.** Event Grid counts what it does: `PublishSuccessCount`, `DeliverySuccessCount`,
   `DeliveryAttemptFailCount` and `DeadLetteredCount`. Read them from the CLI:

   ```bash
   az monitor metrics list --resource "$TOPIC_ID" \
     --metrics PublishSuccessCount DeliverySuccessCount DeliveryAttemptFailCount DeadLetteredCount \
     --interval PT1M --aggregation Total --offset 30m --output table
   ```

   The same numbers are in the portal under the topic's **Metrics**. A metric can show up a little after the event it counts;
   run the command again if a value is missing.
3. **The dead-letter container.** Event Grid writes the dead-letter blob five minutes after the last attempt, not at the moment
   it gives up. When it has, list the container and read the blob:

   ```bash
   az storage blob list --account-name "$STORAGE_ACCOUNT" --container-name "$DEADLETTER_CONTAINER" \
     --auth-mode login --query "[].name" --output tsv
   az storage blob download --account-name "$STORAGE_ACCOUNT" --container-name "$DEADLETTER_CONTAINER" \
     --auth-mode login --name "<blob name from the list>" --file deadletter.json
   cat deadletter.json
   ```

   The blob holds the undelivered event, with fields that say why it is there: `deadLetterReason`, `deliveryAttempts` and
   `lastDeliveryOutcome`. Delete `deadletter.json` when you have read it.

The reason matters. A handler that raises an error is retried until a limit is reached. An endpoint that answers that the
request itself is bad (HTTP 400 or 413) is not retried at all, and the event is scheduled for dead-lettering (the blob write is asynchronous). If you did not set a
dead-letter location, the event is dropped and the metrics are all that show it.

#### The same failure, answered with a 400

The Event Grid trigger fails by raising an error, and Event Grid retries. The `webhook` function fails differently: when
the event has `failOnPurpose`, it answers `400` on its own. Subscribe it with the same limits and the same dead-letter
destination. Delete the first subscription so that only the webhook gets the next event. The webhook's function key goes in
the endpoint's `code` parameter. Creating the subscription starts the validation handshake from the earlier lab; the
command succeeds only because the function answers it.

```bash
WEBHOOK_HOST="$(az functionapp show --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --query defaultHostName --output tsv)"
WEBHOOK_KEY="$(az functionapp function keys list --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --function-name webhook --query default --output tsv)"

az eventgrid event-subscription delete --name documents-to-function --source-resource-id "$TOPIC_ID"
az eventgrid event-subscription create --name documents-to-webhook \
  --source-resource-id "$TOPIC_ID" --endpoint "https://$WEBHOOK_HOST/api/webhook?code=$WEBHOOK_KEY" --endpoint-type webhook \
  --max-delivery-attempts 3 --event-ttl 5 \
  --deadletter-endpoint "$STORAGE_ID/blobServices/default/containers/$DEADLETTER_CONTAINER"

python 01-publish-events.py --fail
```

Treat the function key like a password. The function's **Invocations** show one invocation of `webhook` for the event, with no
retries, where the Event Grid trigger showed several. Wait for the dead-letter blob as before, then list the container: it
now holds the blob from the first run and the new one. Download both and compare `deliveryAttempts`, `deadLetterReason`
and `lastDeliveryOutcome`. The event the handler rejected with a 400 was scheduled for dead-lettering at once, and is not
retried; the event the trigger failed on went through its attempts first. A 400 is the handler saying that this event can
never be accepted, so retrying it would only repeat the answer.

### Teaching checkpoints: choosing sources, filters, and delivery policies

- The classic topic limit is 500 event subscriptions per topic. Use independent topics within an Event Grid domain for a many-customer design with scoped access and a shared publishing endpoint. A system topic represents an Azure resource and a partner topic represents an integrated external publisher.
- A native Azure Functions Event Grid destination handles subscription validation; the lab webhook illustrates returning HTTP 200 with a JSON `validationResponse`. Publisher authorization (Entra or, when enabled, `aeg-sas-key` / `aeg-sas-token`) is separate from endpoint validation and subscription event lifetime.
- A numeric greater-than filter excludes the boundary value itself. OR alternatives belong inside one comparison; separate advanced comparisons form AND. A season-dependent business condition needs an evaluated event property (such as `currentSeason=true`) or a maintained subscription filter, not an implicit Event Grid clock.
- For the combined prefix and PDF row, expect doc-001 and doc-002. The dead-letter destination and retry policy handle failed deliveries, not excluded events.
- Classic push defaults: up to 30 attempts and 1,440 minutes, ending when the applicable limit is reached. HTTP 400 or 413 can schedule immediate dead-lettering rather than retrying, but the blob write is asynchronous. Without a configured destination events can be dropped. Fix the issue before explicitly replaying; the dead-letter container does not replay itself.

References: [Quotas](https://learn.microsoft.com/azure/event-grid/quotas-limits), [Event filtering](https://learn.microsoft.com/azure/event-grid/event-filtering), [Delivery and retry](https://learn.microsoft.com/azure/event-grid/delivery-and-retry), [Manage delivery](https://learn.microsoft.com/azure/event-grid/manage-event-delivery).

## Clean up

```bash
az group delete --name rg-demo-ai200-m5-eventgrid --yes --no-wait
```

Cost while it exists: Event Grid bills by operation, and the few events in these labs are well inside its monthly free
amount (see the Azure Event Grid pricing page). The function app on Flex Consumption costs only while it runs functions. The
storage account and Application Insights are billed by what they hold and receive. Leave the virtual environment with
`deactivate` and delete `deadletter.json` if you downloaded it.
