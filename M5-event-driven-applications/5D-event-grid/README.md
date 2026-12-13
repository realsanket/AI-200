# 5D · Azure Event Grid

When a document finishes processing, other parts of a system want to know: one updates a status page, another sends a
notification, another archives the result. This section uses Azure Event Grid to announce `Document.Processed` and
`Document.Failed` events to whoever listens, without the processor knowing who that is. You publish events to a custom topic
from Python, deliver them to a function, filter which ones arrive, and watch what happens when the function fails.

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
| Function app on Flex Consumption (Python 3.13), no functions | `func-ai200-eg-<random>` | the handler you deploy in the first lab |
| A role for you | Storage Blob Data Reader on the storage account | so you can list and read dead-lettered events from the CLI |

`setup.sh` also registers the `Microsoft.EventGrid` resource provider, which a subscription needs before it can use Event Grid.
It makes no topic and no subscription: those are what this section teaches.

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
| Events versus messages: Event Grid explained | no files: a concept |
| System topics and custom topics | no files: a concept (the lab that follows creates a custom topic) |
| Create an Event Grid trigger and subscription | [Create an Event Grid trigger and subscription](#create-an-event-grid-trigger-and-subscription), [functions/eventgrid-trigger/](functions/eventgrid-trigger/) |
| Publish custom document-processing events from Python | [Publish custom document-processing events from Python](#publish-custom-document-processing-events-from-python), [01-publish-events.py](01-publish-events.py) |
| Filter events by type, subject and properties | [Filter events by type, subject and properties](#filter-events-by-type-subject-and-properties), [02-publish-for-filters.py](02-publish-for-filters.py) |
| Event delivery, retries and dead-lettering | no files: a concept |
| Troubleshoot a failing event handler | [Troubleshoot a failing event handler](#troubleshoot-a-failing-event-handler), [01-publish-events.py](01-publish-events.py) |

The two concept lectures need one command each, if you want to see them for yourself. A system topic is made for an Azure
resource that already publishes events, so the topic types are the Azure services that do:

```bash
az eventgrid topic-type list --query "[].name" --output tsv
```

The output includes `Microsoft.Storage.StorageAccounts` and `Microsoft.Resources.ResourceGroups`. You do not create the
event source for these topics; you subscribe to events the service already raises. A custom topic is the opposite: your own
code publishes to it. The next lab creates one.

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

Create the custom topic. A new topic accepts events in the Event Grid event schema unless you choose another with
`--input-schema`, and this section uses that default:

```bash
TOPIC_NAME="topic-ai200-docs-$NAME_SUFFIX"
az eventgrid topic create --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --location "$LOCATION"
TOPIC_ID="$(az eventgrid topic show --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --query id --output tsv)"
```

A subscription tells Event Grid where to deliver a topic's events. For a function, the endpoint is the function's resource id.
Read it, then create the subscription with `--endpoint-type azurefunction`:

```bash
FUNCTION_ID="$(az functionapp function show --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --function-name process_document_event --query id --output tsv)"

az eventgrid event-subscription create --name documents-to-function \
  --source-resource-id "$TOPIC_ID" --endpoint "$FUNCTION_ID" --endpoint-type azurefunction
```

The command prints the subscription as JSON, with `provisioningState` set to `Succeeded` when it is ready. The function now
receives everything published to the topic. The next lab publishes to it.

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

### Filter events by type, subject and properties

Without a filter a subscription receives every event on its topic. Filters narrow that down at the subscription, so the
publisher never changes. Publish five events that differ in type, subject and data:

```bash
python 02-publish-for-filters.py
```

```
Document.Processed   documents/doc-001    {'jobId': 'job-101', 'documentId': 'doc-001', 'pages': 3}
Document.Processed   documents/doc-002    {'jobId': 'job-102', 'documentId': 'doc-002', 'pages': 40}
Document.Failed      documents/doc-003    {'jobId': 'job-103', 'documentId': 'doc-003', 'reason': 'unreadable file'}
Document.Processed   archive/doc-004      {'jobId': 'job-104', 'documentId': 'doc-004', 'pages': 25}
Document.Failed      archive/doc-005      {'jobId': 'job-105', 'documentId': 'doc-005', 'reason': 'file too large'}
```

The subscription from the first lab has no filter, so the function receives all five. Now filter. To make sure no filter from a
previous step is left behind, each step deletes the subscription and creates it again. Run the publisher after each one, and
check **Invocations** (or the function's logs) for which events arrived.

By event type. Only `Document.Failed` (events 3 and 5):

```bash
az eventgrid event-subscription delete --name documents-to-function --source-resource-id "$TOPIC_ID"
az eventgrid event-subscription create --name documents-to-function \
  --source-resource-id "$TOPIC_ID" --endpoint "$FUNCTION_ID" --endpoint-type azurefunction \
  --included-event-types Document.Failed
python 02-publish-for-filters.py
```

By subject. Only subjects that begin with `documents/` (events 1, 2 and 3). `--subject-ends-with` works the same way from the
other end:

```bash
az eventgrid event-subscription delete --name documents-to-function --source-resource-id "$TOPIC_ID"
az eventgrid event-subscription create --name documents-to-function \
  --source-resource-id "$TOPIC_ID" --endpoint "$FUNCTION_ID" --endpoint-type azurefunction \
  --subject-begins-with documents/
python 02-publish-for-filters.py
```

By a value in the data. Only events whose `data.pages` is greater than 10 (events 2 and 4). An advanced filter is a key, an
operator and one or more values:

```bash
az eventgrid event-subscription delete --name documents-to-function --source-resource-id "$TOPIC_ID"
az eventgrid event-subscription create --name documents-to-function \
  --source-resource-id "$TOPIC_ID" --endpoint "$FUNCTION_ID" --endpoint-type azurefunction \
  --advanced-filter data.pages NumberGreaterThan 10
python 02-publish-for-filters.py
```

Event 1 has 3 pages, and events 3 and 5 have no `pages` in their data, so none of them match. An event that does not match is
not delivered, and it is not an error. Several values in one advanced filter mean any of them; several advanced filters mean
an event must satisfy all of them.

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
3. **The dead-letter container.** Event Grid writes the dead-letter blob a few minutes after the last attempt, not at the moment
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
request itself is bad (HTTP 400 or 413) is not retried at all, and the event is dead-lettered at once. If you did not set a
dead-letter location, the event is dropped and the metrics are all that show it.

## Clean up

```bash
az group delete --name rg-demo-ai200-m5-eventgrid --yes --no-wait
```

Cost while it exists: Event Grid bills by operation, and the few events in these labs are well inside its monthly free
amount (see the Azure Event Grid pricing page). The function app on Flex Consumption costs only while it runs functions. The
storage account and Application Insights are billed by what they hold and receive. Leave the virtual environment with
`deactivate` and delete `deadletter.json` if you downloaded it.
