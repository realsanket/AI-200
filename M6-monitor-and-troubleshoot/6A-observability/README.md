# 6A · Azure Monitor, OpenTelemetry and KQL

This section follows one problem from start to finish: `POST /process-document` on a small API answers HTTP 500, and you find out
why. Two tiny Python APIs make the problem: the `api` takes the request and calls the `backend`, which pretends to process a
document and can be told to be slow or to fail. You collect their container logs, learn the query language, add OpenTelemetry,
follow one request across both services in Application Insights, and finish by finding the root cause with KQL: a backend
timeout.

## Starting state

This section starts from the two apps (in this folder), a place to run them and the Azure Monitor resources they report to.
`setup.sh` makes the last two, because the videos are about using them, and because registries, identities and Container Apps
environments have their own sections:

- a resource group (`rg-demo-ai200-m6-monitor` unless you pass another name),
- a Log Analytics workspace, and a workspace-based Application Insights resource that stores its data in it,
- a container registry that holds both images (`api:1.0` and `backend:1.0`), built in the cloud,
- an identity that may pull from that registry, so the registry needs no password,
- a Container Apps environment that sends its logs to the workspace.

It does not deploy the apps: the first lab does that.

```bash
./setup.sh                      # the default group, in eastus2
./setup.sh <resource-group> <location>
```

It prints what it made and writes the values the labs use into `.env` (it stays on your machine). The Application Insights
connection string in it says where telemetry goes; Microsoft's documentation says the key in it is not a secret, but keep the
file private anyway. Every lab below starts by loading it:

```bash
set -a; source .env; set +a
```

You need the Azure CLI signed in (`az login`), and Python 3.13 to run the apps on your machine.

### The two apps

| App | Endpoint | What it does |
|---|---|---|
| [api/](api/) | `POST /process-document` | Calls the backend's `/process` and waits at most 1 second (`TIMEOUT_SECONDS`). If the backend is slower or fails, the api prints a line about it and answers HTTP 500. Needs `BACKEND_URL`. |
| [backend/](backend/) | `POST /process` | Answers `{"status": "processed"}`. `BACKEND_MODE` decides how: `ok` at once (the default), `slow` after 3 seconds (`SLOW_SECONDS`), `fail` with an error. |

Both print a line for every request, so there is always something in the console log.

## Lectures

| Lecture | Files |
|---|---|
| Azure Monitor: metrics, logs and Log Analytics | no files: a concept |
| Collect container logs using Azure Monitor | `setup.sh`, `api/`, `backend/`, and the section below |
| KQL: where, project, summarize and render | [queries/01-container-logs.kql](queries/01-container-logs.kql) |
| OpenTelemetry: traces, spans and context propagation | no files: a concept |
| Instrument Python services with OpenTelemetry | `api/app.py`, `backend/app.py` and the section below |
| Follow a distributed request in Application Insights | the section below |
| KQL: diagnose failures, latency and queryable metrics | [queries/02-diagnose-failures-and-latency.kql](queries/02-diagnose-failures-and-latency.kql) |

### Collect container logs using Azure Monitor

Deploy both apps, make them print, and read what they printed three ways. The backend gets an internal ingress, so only other
apps in the environment can reach it; the api gets an external one. One replica of each always runs (`--min-replicas 1`), so
there is always a replica to read from and the first request is not a cold start.

```bash
az containerapp create --name backend --resource-group "$RESOURCE_GROUP" --environment "$ENVIRONMENT" \
  --image "$REGISTRY.azurecr.io/backend:1.0" \
  --user-assigned "$IDENTITY_ID" --registry-server "$REGISTRY.azurecr.io" --registry-identity "$IDENTITY_ID" \
  --ingress internal --target-port 8000 --min-replicas 1 --max-replicas 1 \
  --env-vars BACKEND_MODE=ok

API_FQDN=$(az containerapp create --name api --resource-group "$RESOURCE_GROUP" --environment "$ENVIRONMENT" \
  --image "$REGISTRY.azurecr.io/api:1.0" \
  --user-assigned "$IDENTITY_ID" --registry-server "$REGISTRY.azurecr.io" --registry-identity "$IDENTITY_ID" \
  --ingress external --target-port 8000 --min-replicas 1 --max-replicas 1 \
  --env-vars BACKEND_URL=http://backend \
  --query properties.configuration.ingress.fqdn --output tsv)
echo "$API_FQDN"
```

The api finds the backend by its app name: container apps in the same environment reach each other at `http://<app-name>`.
Send a request:

```bash
curl --silent --request POST "https://$API_FQDN/process-document"
```

```
{"status":"processed"}
```

**1. The log stream: live, nothing stored.** It shows what the replica prints right now:

```bash
az containerapp logs show --name api --resource-group "$RESOURCE_GROUP" --type console --tail 20 --format text
az containerapp logs show --name backend --resource-group "$RESOURCE_GROUP" --type console --tail 20 --format text
```

```
api: sending the document to the backend
backend: processing a document, mode=ok
```

`--type console` is what your app prints (its stdout and stderr: the Dockerfiles set `PYTHONUNBUFFERED` so each `print` arrives
at once); `--type system` is what the Container Apps service writes about the app (revisions, replicas). Add `--follow` to keep
the stream open. In the portal it is each app's **Log stream** page, not **Logs**.

**2. The workspace: stored, a few minutes late.** The environment sends every console and system line to the Log Analytics
workspace. Expect a delay of several minutes before new lines can be queried. Then, from the command line (the first time, the
CLI asks to install the `log-analytics` extension: `az extension add --name log-analytics`):

```bash
az monitor log-analytics query --workspace "$WORKSPACE_ID" --output table \
  --analytics-query "ContainerAppConsoleLogs_CL | where ContainerAppName_s == 'api' | project TimeGenerated, ContainerAppName_s, Log_s | take 5"
```

**3. The portal.** Open the workspace, select **Logs**, switch to KQL mode, and find the two tables under **Custom logs** on the
**Tables** tab: `ContainerAppConsoleLogs_CL` and `ContainerAppSystemLogs_CL`. Run the same query there. A table appears once its
first record has arrived.

### KQL: where, project, summarize and render

Make the backend slow, so there is something to find. Changing an environment variable creates a new revision of the backend.
Once it runs, send a few requests: each one answers HTTP 500 after about a second, because the api gives up waiting.

```bash
az containerapp update --name backend --resource-group "$RESOURCE_GROUP" --set-env-vars BACKEND_MODE=slow

for i in 1 2 3 4 5; do
  curl --silent --output /dev/null --write-out "%{http_code} %{time_total}s\n" --request POST "https://$API_FQDN/process-document"
done
```

```
500 1.03s
```

(five lines like it). Wait a few minutes for the lines to reach the workspace, open the workspace's **Logs** page in KQL mode, and
open [queries/01-container-logs.kql](queries/01-container-logs.kql). Each query is the lines up to the next blank line (a blank
line cannot be inside a query); put the cursor in one and press `Shift+Enter`.

| Query | Operator | What you learn |
|---|---|---|
| 1 | `take` | the shape of the table: any 10 rows |
| 2 | `where` | only the api's lines from the last hour |
| 3 | `project` | only the columns you want to read |
| 4 | `top` | the newest 5 lines (`take` is any rows, `top` is the rows you asked for) |
| 5 | `where` with `has` | the lines that say a call failed |
| 6 | `summarize` | how many times each app printed each line |
| 7 | `bin`, `render` | the same counting per minute, drawn as a chart |

### Instrument Python services with OpenTelemetry

Until now the apps only printed. The Azure Monitor OpenTelemetry distro adds traces, metrics and logs with one call. These are the
lines in [api/app.py](api/app.py) and [backend/app.py](backend/app.py) (and the package in each `requirements.txt`):

```python
from azure.monitor.opentelemetry import configure_azure_monitor

if os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    configure_azure_monitor()

from flask import Flask
```

```
azure-monitor-opentelemetry==1.8.12
```

- `configure_azure_monitor()` reads the connection string from the `APPLICATIONINSIGHTS_CONNECTION_STRING` environment variable,
  the way Microsoft recommends for production. The `if` only lets the app start without one, which is how the first labs ran it.
- The distro brings its own instrumentation for Flask and `requests` (and others), switched on by default. Flask makes a span for
  every incoming request; `requests` makes a span for every outgoing call and passes the trace context on to the other service. That
  is why you add no code to join the two services into one trace.
- Import Flask after `configure_azure_monitor()`. With the versions pinned here, a Flask imported before it is not instrumented and
  its incoming requests produce no spans.
- Give each service its own name with `OTEL_SERVICE_NAME`: it becomes the cloud role name, and two services that send to one
  Application Insights resource must have different ones to show as separate nodes on the application map. Each Dockerfile sets it
  (`api`, `backend`).
- The distro's default sampler keeps at most five traces per second, so send requests one after another, not in a burst.

**Run it on your machine first.** `.env` holds the connection string, and `load_dotenv()` finds it. From this folder, once:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r api/requirements.txt -r backend/requirements.txt
```

Then one terminal for each app (run `source .venv/bin/activate` in each) and one for the request. The backend first:

```bash
cd backend
OTEL_SERVICE_NAME=backend BACKEND_MODE=slow flask --app app run --port 8001
```

Then the api, which needs to know where the backend is:

```bash
cd api
OTEL_SERVICE_NAME=api BACKEND_URL=http://localhost:8001 flask --app app run --port 8000
```

And a request:

```bash
curl --include --request POST http://localhost:8000/process-document
```

```
HTTP/1.1 500 INTERNAL SERVER ERROR
```

The api's terminal prints `api: the backend call failed: ... Read timed out. (read timeout=1)`. In the portal, open the Application
Insights resource and its **Live metrics**: the request shows up at once, because Live Metrics bypasses the normal ingestion
pipeline. The stored telemetry follows a few minutes later.

**Then redeploy.** Both container apps get the connection string as an environment variable. Each command creates a new revision:

```bash
az containerapp update --name backend --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APPLICATIONINSIGHTS_CONNECTION_STRING="$APPLICATIONINSIGHTS_CONNECTION_STRING"
az containerapp update --name api --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APPLICATIONINSIGHTS_CONNECTION_STRING="$APPLICATIONINSIGHTS_CONNECTION_STRING"
```

Stop the local servers (`Ctrl+C`) and send requests to the deployed api once the new revisions run:

```bash
curl --silent --output /dev/null --write-out "%{http_code} %{time_total}s\n" --request POST "https://$API_FQDN/process-document"
```

### Follow a distributed request in Application Insights

One failed request, read from the front door to the backend. Send one more (the backend is still slow), then, a few minutes later,
open the Application Insights resource in the portal:

1. **Application map.** Two nodes, `api` and `backend`, and an arrow from the api to the backend. A node is a cloud role, named
   by `OTEL_SERVICE_NAME`; the arrow is an HTTP call the api made to the backend.
2. **Failures.** Select the failing operation, `POST /process-document`, then a sample of it. Select any item to open the
   **end-to-end transaction details**: a Gantt chart of the whole request.
3. **Read the chart.** The top row is the entry point: the incoming request to the api, with the total time and result 500. The call
   to the backend has two rows: the outbound call (a dependency of the api), and the inbound request at the backend. The call row
   ends after about a second, failed: that is the api's timeout. The backend's own row runs about three seconds: it was slow, not
   broken. The exception details beside the chart show the timeout the api raised.

Why the rows join: when the api calls the backend, the `requests` instrumentation adds the trace context to the HTTP call, and the
backend continues the same trace. The trace ID is stored as the operation ID on every row from both services. To see the same
trip as data, open the workspace's **Logs**, copy the operation ID from the details of any row, and run:

```kusto
union AppRequests, AppDependencies
| where OperationId == "<operation id>"
| project TimeGenerated, Type, AppRoleName, Name, DurationMs, Success
| order by TimeGenerated asc
```

This runs in the workspace's **Logs**, so it uses the workspace table names `AppRequests` and `AppDependencies`. `Type` is the
name of the table each row came from. Three rows come back: the api's request, the api's call, and the backend's request.

### KQL: diagnose failures, latency and queryable metrics

Open [queries/02-diagnose-failures-and-latency.kql](queries/02-diagnose-failures-and-latency.kql) in the workspace's **Logs**. The
queries use the workspace tables: `AppRequests`, `AppDependencies`, `AppExceptions`, `AppPerformanceCounters`, and the container
logs table `ContainerAppConsoleLogs_CL`. If you open **Logs** from the Application Insights resource instead, the same data is
`requests`, `dependencies` and `exceptions`, with other column names (`timestamp`, `duration`, `operation_Id`, `cloud_RoleName`).

| Query | Table | Question |
|---|---|---|
| 1 | `AppRequests` | Which requests failed, in which service, with which result code? |
| 2 | `AppRequests` | How slow is each operation? Percentiles, because averages hide the slow tail. |
| 3 | `AppRequests` | A metric made from the logs: requests per minute, succeeded against failed. |
| 4 | `AppDependencies` | How many calls from the api to the backend, how slow, did they work? |
| 5 | `AppRequests`, `AppDependencies` | One failed request across both services, joined on the trace ID (`OperationId`). |
| 6 | `AppRequests`, `AppExceptions` | What was thrown behind the failed requests? |
| 7, 8 | `AppPerformanceCounters` | A stored metric: which counters exist, and the memory each service's process uses. |
| 9 | `ContainerAppConsoleLogs_CL` | What did the containers print meanwhile? |

The SDK's own HTTP calls (it fetches its configuration, and looks for Azure metadata) are recorded as dependencies and exceptions
too, each in a trace of its own. Queries 4 and 6 are written so that they do not count them.

Read the result of query 5 for the root cause: the api's request failed (500) after about a second; its call to the backend failed
after about the same time; the backend's own request ran about three seconds and succeeded. **Root cause: a backend timeout.** The
backend was not broken, it was slower than the api is willing to wait, and the console line from query 9 says the same:
`Read timed out. (read timeout=1)`. `sum(ItemCount)` counts events when sampling is on; `count()` counts only the stored rows.

Now make the backend fail instead of slow, and read the difference: the call comes back at once with 500, the backend's request
is the failed one, and query 6 lists a `RuntimeError`.

```bash
az containerapp update --name backend --resource-group "$RESOURCE_GROUP" --set-env-vars BACKEND_MODE=fail
```

Put it back to normal when you are done:

```bash
az containerapp update --name backend --resource-group "$RESOURCE_GROUP" --set-env-vars BACKEND_MODE=ok
```

## Clean up

```bash
az group delete --name rg-demo-ai200-m6-monitor --yes --no-wait
```

Use your own group's name if you passed one to `setup.sh`. While it exists, the container registry, the two container apps (one
replica of each is always running) and the Log Analytics workspace cost money; Log Analytics charges for the data it ingests, and
Application Insights data is billed through the workspace. Also remove `.venv` and `.env` from this folder when you are done.
