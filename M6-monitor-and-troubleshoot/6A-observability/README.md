# 6A · Azure Monitor, OpenTelemetry and KQL

This folder is taught as three parts of the course: **6A** Azure Monitor and Log Analytics, **6B** OpenTelemetry and Application
Insights, and **6C** Troubleshooting with KQL. They share one set of resources, so do them in that order, or start where you like
with `start-at.sh`.

This section follows one problem of our made-up online shop SketchCart from start to finish. The shop
summarizes the product manuals its suppliers upload. One day `POST /process-document` on a small API answers HTTP 500, and you find out why. Two tiny Python APIs make the problem: the `api` takes the request and calls the `backend`, which pretends to process a
document and can be told to be slow or to fail. You collect their container logs, add OpenTelemetry,
follow one request across both services in Application Insights, learn the query language, and finish by finding the root cause with
KQL: a backend timeout.

![What you build in this section: two container apps send their logs and OpenTelemetry traces to a Log Analytics workspace and Application Insights, and KQL queries find the root cause of an HTTP 500](images/what-you-build.png)

## Starting state

This section starts from the two apps (in this folder), a place to run them and the Azure Monitor resources they report to.
`setup.sh` makes the last two, because the videos are about using them, and because registries, identities and Container Apps
environments have their own sections:

- a resource group (`rg-demo-ai200-monitor` unless you pass another name),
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

**Starting later in the section?** `start-at.sh` makes everything the labs before yours make, with the same commands, and writes the names into
`.env`; then load it as above.

| Lab | What it starts from |
|---|---|
| Collect and inspect container application logs using Azure Monitor | `./setup.sh` |
| Instrument Python applications using OpenTelemetry | both apps running, the backend on `slow`, no telemetry yet, or `./start-at.sh telemetry` |
| Follow a distributed request using Application Insights, KQL fundamentals: where, project, summarize and render, Diagnose application failures, latency and metrics using KQL | both apps sending telemetry, the backend on `slow`, a few failed requests, or `./start-at.sh traces` |

## Lectures

| Lecture | Files |
|---|---|
| **6A · Azure Monitor and Log Analytics** | |
| Overview: Monitoring Azure AI applications | no files: a concept |
| Azure Monitor: metrics, logs and Log Analytics workspaces | no files: a concept. The table names it shows are queried in [queries 14 and 15 of the diagnose file](queries/02-diagnose-failures-and-latency.kql) |
| Collect and inspect container application logs using Azure Monitor | `setup.sh`, `api/`, `backend/`, and the section below |
| **6B · OpenTelemetry and Application Insights** | |
| Understanding OpenTelemetry: traces, spans and context propagation | no files: a concept. The pipeline it draws is built in [otel-by-hand/pipeline.py](otel-by-hand/pipeline.py) |
| Instrument Python applications using OpenTelemetry | `api/app.py`, `backend/app.py`, [otel-by-hand/pipeline.py](otel-by-hand/pipeline.py) and the section below |
| Follow a distributed request using Application Insights | [otel-by-hand/pipeline.py](otel-by-hand/pipeline.py) and the section below |
| **6C · Troubleshooting with KQL** | |
| KQL fundamentals: where, project, summarize and render | [queries/01-container-logs.kql](queries/01-container-logs.kql) (queries 1 to 10) |
| Diagnose application failures, latency and metrics using KQL | [queries/02-diagnose-failures-and-latency.kql](queries/02-diagnose-failures-and-latency.kql) (queries 1 to 15) |

### Collect and inspect container application logs using Azure Monitor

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
echo "API_FQDN=$API_FQDN" >> .env     # so the later labs find it
echo "$API_FQDN"
```

If you create the two apps in the portal instead, create the backend first, then the api: **Container Apps** > **Create** >
**Container App**, in your resource group.

| Tab | `backend` | `api` |
|---|---|---|
| Basics: name, and the environment `sketchcart-env` | `backend` | `api` |
| Container: clear the quickstart image; your Azure Container Registry, authentication with the managed identity `id-sketchcart-pull`; image and tag | `backend`, `1.0` | `api`, `1.0` |
| Container: environment variable | `BACKEND_MODE` = `ok` | `BACKEND_URL` = `http://backend` |
| Ingress: enabled, target port `8000` | limited to the Container Apps environment | accepting traffic from anywhere |

Then, in each app, open **Scale**, set the minimum and the maximum replicas to 1, and save it as a new revision. Last, add the line
`API_FQDN=<the api app's address, without https://>` to `.env` yourself: the later labs read it from there.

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
workspace. `setup.sh` set that up when it created the environment (this is its line; you do not run it again), with the two
options that name the destination and the workspace:

```bash
az containerapp env create --name "$ENVIRONMENT" --resource-group "$GROUP" --location "$LOCATION" \
  --logs-destination log-analytics --logs-workspace-id "$WORKSPACE_ID" --output none
```

The apps need no code for this: it is the environment that collects what they print. Expect a delay of several minutes before new
lines can be queried. Then, from the command line (the first time, the CLI asks to install the `log-analytics` extension:
`az extension add --name log-analytics`):

```bash
az monitor log-analytics query --workspace "$WORKSPACE_ID" --output table \
  --analytics-query "ContainerAppConsoleLogs_CL | where ContainerAppName_s == 'api' | project TimeGenerated, ContainerAppName_s, Log_s | take 5"
```

**3. The portal.** Open the workspace, select **Logs**, switch to KQL mode, and find the two tables under **Custom logs** on the
**Tables** tab: `ContainerAppConsoleLogs_CL` and `ContainerAppSystemLogs_CL`. Run the same query there. A table appears once its
first record has arrived. `take 5` returns any five rows, and some may be start-up lines of the web server. If your line is not
among them, change `5` to `50`.

One workspace can take the logs of other compute as well, each in a table of its own: an AKS cluster's container logs go to
`ContainerLogV2`, and a function app's logs to `FunctionAppLogs`. This section deploys only Container Apps, so those two tables
do not exist in your workspace. [Query 15 of the diagnose file](queries/02-diagnose-failures-and-latency.kql) reads all three in
one query, and says what happens when a table is missing.

**Before you leave: make the backend slow**, so there is something to find in the labs that follow. Changing an environment variable creates a new revision of the backend.
Once it runs, send a request:

```bash
az containerapp update --name backend --resource-group "$RESOURCE_GROUP" --set-env-vars BACKEND_MODE=slow

curl --include --request POST "https://$API_FQDN/process-document"
```

It answers with status 500 after about a second, because the api gives up waiting. The api's log now has
`api: the backend call failed: ... Read timed out.`, followed by a Python traceback. In the workspace, each line of the traceback
is a row of its own. The backend's log only says `mode=slow`, with no error.

To have a few more failures, you can send five requests in a loop:

```bash
for i in 1 2 3 4 5; do
  curl --silent --output /dev/null --write-out "%{http_code} %{time_total}s\n" --request POST "https://$API_FQDN/process-document"
done
```

```
500 1.03s
```

(five lines like it). Leave the backend like this: the next labs start from it.

**Two more places to look, in the portal.** In the `api` app, open **Metrics**, choose the metric **Requests**, and split it by
**Status Code Category**: the chart shows that there were errors and when, not why. In the `backend` app, open **Activity log**:
it shows the change of `BACKEND_MODE`, when it was made and by whom.

A few minutes later, the workspace shows the backend's old and new lines together. The replica that printed `mode=ok` is gone, and
its line is still there (select the `TimeGenerated` column heading to sort the rows):

```bash
az monitor log-analytics query --workspace "$WORKSPACE_ID" --output table \
  --analytics-query "ContainerAppConsoleLogs_CL | where ContainerAppName_s == 'backend' | project TimeGenerated, ContainerAppName_s, Log_s | take 50"
```

### Instrument Python applications using OpenTelemetry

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
  the way Microsoft recommends for production. The `if` only lets the app start without one, which is how the first lab ran it.
- The distro brings its own instrumentation for Flask and `requests` (and others), switched on by default. Flask makes a span for
  every incoming request; `requests` makes a span for every outgoing call and passes the trace context on to the other service. That
  is why you add no code to join the two services into one trace.
- Import Flask after `configure_azure_monitor()`. With the versions pinned here, a Flask imported before it is not instrumented.
  Started with `gunicorn`, as in the containers, the app runs but its incoming requests produce no spans. Started with `flask run`,
  it stops with `Failed to find Flask application`.
- Give each service its own name with `OTEL_SERVICE_NAME`: it becomes the cloud role name, and two services that send to one
  Application Insights resource must have different ones to show as separate nodes on the application map. Each Dockerfile sets it
  (`api`, `backend`).
- The distro's default sampler keeps at most five traces per second, so send requests one after another, not in a burst. Sampling
  is the part of the pipeline that decides which traces to keep. For the distro you choose it with two environment variables:
  `OTEL_TRACES_SAMPLER=microsoft.fixed_percentage` and `OTEL_TRACES_SAMPLER_ARG=0.1` keep about one trace in ten, instead of the
  default `microsoft.rate_limited` at five traces per second. The by-hand pipeline below sets the sampler in code.
- That default sampler, in the api and in the backend, does not follow a caller that decided not to keep a trace: each decides for
  itself. So when the script below runs with `APP_ENV=production` and drops its own span, the api and the backend may still keep
  theirs.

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

When the connection string is set, Flask prints only `Serving Flask app` and `Debug mode: off`. The line with the address is a
log message, and it goes to Application Insights instead.

In the portal, open the Application Insights resource and its **Live metrics** now: the page receives data only while it is open.
Then send a request:

```bash
curl --include --request POST http://localhost:8000/process-document
```

```
HTTP/1.1 500 INTERNAL SERVER ERROR
```

The api's terminal prints `api: the backend call failed: ... Read timed out. (read timeout=1)`. On **Live metrics** the request
shows up at once, because Live Metrics bypasses the normal ingestion pipeline. The stored telemetry follows a few minutes later.

**Then redeploy.** Both container apps get the connection string as an environment variable. Each command creates a new revision:

```bash
az containerapp update --name backend --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APPLICATIONINSIGHTS_CONNECTION_STRING="$APPLICATIONINSIGHTS_CONNECTION_STRING"
az containerapp update --name api --resource-group "$RESOURCE_GROUP" \
  --set-env-vars APPLICATIONINSIGHTS_CONNECTION_STRING="$APPLICATIONINSIGHTS_CONNECTION_STRING"
```

In the portal, do this for each app: **Revisions and replicas** > **Create new revision**, edit the container, and under
**Environment variables** add `APPLICATIONINSIGHTS_CONNECTION_STRING` with the value from the **Overview** page of the Application
Insights resource. Then create the revision.

Stop the local servers (`Ctrl+C`) and send five requests to the deployed api once the new revisions run, so that the next lab
has several failures to look at:

```bash
for i in 1 2 3 4 5; do
  curl --silent --output /dev/null --write-out "%{http_code} %{time_total}s\n" --request POST "https://$API_FQDN/process-document"
done
```

**The same pipeline, by hand.** `configure_azure_monitor()` creates a tracer provider, the Azure Monitor trace exporter and a
`BatchSpanProcessor` that connects them, and registers the provider as the global one. [otel-by-hand/pipeline.py](otel-by-hand/pipeline.py)
builds the same parts one by one, in the order a trace needs them:

| # | Part | The line | What it does |
|---|---|---|---|
| 1 | Tracer provider | `provider = TracerProvider(sampler=...)`, then `trace.set_tracer_provider(provider)` | makes tracers and holds the sampler; registered as the global provider first, before `trace.get_tracer(...)` and before any span exists |
| 2 | Exporter | `AzureMonitorTraceExporter(connection_string=...)` | sends spans to Azure Monitor |
| 3 | Span processor | `BatchSpanProcessor(exporter)`, then `provider.add_span_processor(...)` | connects the exporter to the provider: hands each ended span to the exporter, in batches |
| 4 | Spans | `with tracer.start_as_current_span("process_request"):` | the work you want traced |

The script needs no package beyond the ones you installed: the distro brings the OpenTelemetry SDK, the exporter and the
`requests` instrumentation, and the script reads the connection string from `.env`, as the apps do. The local servers are stopped,
so point the script at the deployed api with `API_URL`. From this folder, in a terminal where the virtual environment is active and
`.env` is loaded:

```bash
export API_URL="https://$API_FQDN/process-document"
cd otel-by-hand
OTEL_SERVICE_NAME=client python pipeline.py
```

```
sending traceparent: 00-<trace id>-<span id>-<flags>
the api answered 500
```

The api answers 500 because the backend is still slow. The first line is the `traceparent` header: the version (`00`), the trace
ID, the ID of the span that sends it, and the flags.

- `BatchSpanProcessor` queues ended spans and sends them in the background, in batches. `SimpleSpanProcessor`, from the same
  module, sends each span at once, when it ends. Neither one decides which traces are kept: they only move spans, and so does the
  exporter. The last line of the script, `provider.force_flush()`, sends what the batch processor still holds before the script
  ends.
- The sampler is on the provider. `ParentBased(root=...)` keeps the decision of the caller when a span has a parent; `root`
  decides only for a trace that starts here, which is every trace of this script. By default (`APP_ENV` unset) the root keeps
  every trace, which is what you want while testing: `ALWAYS_ON`. With `APP_ENV=production` it is `TraceIdRatioBased(0.1)`: about
  one trace in ten, a statistical target and not an exact count. `TraceIdRatioBased` on its own would ignore the caller's
  decision, which is why it sits inside `ParentBased`. OpenTelemetry's pages for other languages write the same three samplers as
  `AlwaysOnSampler`, `ParentBasedSampler` and `TraceIdRatioBasedSampler(0.1)`.
- A span does not cross the network by itself. The script puts the current context into the request headers with `inject`, and the
  api's Flask instrumentation reads the `traceparent` header and continues the trace. The other way is to instrument the HTTP
  client, so that every call it makes carries the header: `PROPAGATE=instrument`. With neither, the api starts a trace of its own.
  The next section runs all three.

**Moving from the old Application Insights SDK.** Three steps, in this order: instrument the code with the OpenTelemetry SDK (the
lines above), configure the exporter (the connection string, or `AzureMonitorTraceExporter`), redeploy (`az containerapp update`
makes a new revision). `TelemetryClient.TrackEvent()` belongs to the old Application Insights SDK, not to OpenTelemetry: take
such calls out, and use one instrumentation path, not two. A metrics "view" in the OpenTelemetry SDK customizes the metrics the SDK
outputs. It has no part in correlating traces.

**Azure Functions (not part of this example).** A function app has a host process and a worker process, and OpenTelemetry is
enabled in both: in the host's `host.json` and in your code project. From Microsoft's how-to for Python:

- in `host.json`, add `"telemetryMode": "OpenTelemetry"` at the root (the `logging.applicationInsights` section of `host.json`
  then no longer applies);
- keep the app setting `APPLICATIONINSIGHTS_CONNECTION_STRING`, and set `PYTHON_APPLICATIONINSIGHTS_ENABLE_TELEMETRY` to `true`,
  so that the host lets the Python worker send its logs itself and does not add a second, host-level copy;
- put `azure-monitor-opentelemetry` in `requirements.txt`, and call `configure_azure_monitor()` in `function_app.py` (the page says
  the app setting makes that call unnecessary).

### Follow a distributed request using Application Insights

One failed request, read from the front door to the backend. Send one more (the backend is still slow), then, a few minutes later,
open the Application Insights resource in the portal:

1. **Application map.** Two nodes, `api` and `backend`, and an arrow from the api to the backend. A node is a cloud role, named
   by `OTEL_SERVICE_NAME`; the arrow is an HTTP call the api made to the backend. You may also see a node called `client`, from
   `pipeline.py`, and one for `settings.sdk.monitor.azure.com`, which the package calls to fetch its own settings.
2. **Failures.** Under **Investigate**, open **Failures**, select the operation `POST /process-document`, then **Drill into** and
   choose a sample. It opens the **end-to-end transaction details**: a Gantt chart of the whole request. If the first row is
   `process_request`, the sample was sent by `pipeline.py`: go back and choose another one.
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

**Send the request with and without its context.** Those rows joined because the `requests` instrumentation put the trace context
into the api's call to the backend. A span on its own does not do that. [otel-by-hand/pipeline.py](otel-by-hand/pipeline.py) makes the
same call from a third service, `client`, and you can run it three ways. From the `otel-by-hand` folder, with the api and the
backend running (on your machine as in the previous section, or the deployed api, which you point it at first). Activate the virtual
environment and load `.env` first; if you have no `.venv` yet, make it with the
[three set-up commands](#instrument-python-applications-using-opentelemetry):

```bash
source ../.venv/bin/activate
set -a; source ../.env; set +a
export API_URL="https://$API_FQDN/process-document"
```

```bash
OTEL_SERVICE_NAME=client python pipeline.py                        # sends the traceparent header
OTEL_SERVICE_NAME=client PROPAGATE=none python pipeline.py         # sends nothing
OTEL_SERVICE_NAME=client PROPAGATE=instrument python pipeline.py   # the requests instrumentation sends it
```

The first run prints the `traceparent` it sends. A few minutes later, in the workspace's **Logs**:

```kusto
union AppRequests, AppDependencies
| where TimeGenerated > ago(30m)
| where AppRoleName in ("client", "api", "backend")
| where Name in ("process_request", "POST /process-document", "POST /process")
| project TimeGenerated, OperationId, Type, AppRoleName, Name, DurationMs, Success
| order by OperationId, TimeGenerated asc
```

The `Name` filter leaves out the SDK's own housekeeping calls. Rows with the same `OperationId` belong to one trace. The three
runs make four operation IDs, and other requests of the last 30 minutes show up as groups without a `client` row:

- **With the context sent** (the first run), there are 4 rows. The `client`, `api` and `backend` rows share one `OperationId`: it is the trace ID
  that the `traceparent` header carried. The `client` row comes from the `AppDependencies` table, because a span that is not a
  server span is stored as a dependency.
- **With `PROPAGATE=none`**, the `client` span has an `OperationId` of its own (1 row), and the api and the backend have another
  (3 rows): one request, two traces. The span alone did not join them.
- **With `PROPAGATE=instrument`**, there are 5 rows: the `client` rows, the api's and the backend's share one `OperationId` again,
  without any `inject` code. The `client` has one more row, the HTTP call to the api that the `requests` instrumentation recorded.

The `process_request` row shows `Success` true, although the api answered 500. A span judges only its own work: the script got an
answer and printed it, and nothing in its code marks the span as failed.

### KQL fundamentals: where, project, summarize and render

You have the two apps' console lines in the workspace, and now KQL, the workspace's query language, to ask them questions. These
queries look back one hour, so send a few requests first. The backend is still slow: each one answers HTTP 500 after about a second.
Run the loop, wait two or three minutes, and run it again, so that the chart of query 9 has two groups of requests.

```bash
for i in 1 2 3 4 5; do
  curl --silent --output /dev/null --write-out "%{http_code} %{time_total}s\n" --request POST "https://$API_FQDN/process-document"
done
```

Wait a few minutes for the lines to reach the workspace, open the workspace's **Logs** page in KQL mode, and
open [queries/01-container-logs.kql](queries/01-container-logs.kql). Each query is the lines up to the next blank line (a blank
line cannot be inside a query); put the cursor in one and press `Shift+Enter`.

| Query | Operator | What you learn |
|---|---|---|
| 1 | `take` | the shape of the table: any 10 rows |
| 2 | `where` | only the api's lines from the last hour |
| 3 | `project` | only the columns you want to read |
| 4 | `top` | the newest 5 lines (`take` is any rows, `top` is the rows you asked for) |
| 5 | `where` with `has` | the lines that say a call failed |
| 6 | `extend` | add a calculated column to every row |
| 7 | `summarize` | how many times each app printed each line |
| 8 | `distinct` | the unique values of a column, without counting them |
| 9 | `bin`, `render` | lines counted per minute, drawn as a chart |
| 10 | `summarize`, `order by` | one row per group, sorted by the count; the time comes from the Time range picker |

Each operator has one job. `where` filters rows. `project` picks columns. `extend` adds a column. `summarize` aggregates: one row
per group, not one per line. `distinct` lists the unique values and does not count them. `order by` sorts. `render` draws a
chart. `project`, `extend`, `distinct` and `render` neither filter rows nor aggregate them: a question that asks for a time
filter and a count needs `where` and `summarize`.

Queries 2 to 9 each carry their own `where TimeGenerated > ago(1h)`. Query 10 leaves the time to the Logs page instead, on
purpose: the page has a **Time range** dropdown, set to **Last 24 hours** by default, and a query without a time filter of its own
returns only records inside it. When the query filters on `TimeGenerated` itself, the dropdown changes to **Set in query**. In query 10, `order by lines desc` sorts on the count, so the app that printed the most lines is first. It is not an
alphabetical sort by app name; change the last line to `order by ContainerAppName_s asc` to see that one.

### Diagnose application failures, latency and metrics using KQL

Open [queries/02-diagnose-failures-and-latency.kql](queries/02-diagnose-failures-and-latency.kql) in the workspace's **Logs**. The
queries use the workspace tables: `AppRequests`, `AppDependencies`, `AppExceptions`, `AppPerformanceCounters`, and the container
logs table `ContainerAppConsoleLogs_CL`. If you open **Logs** from the Application Insights resource instead, the same data is
`requests`, `dependencies` and `exceptions`, with other column names. It is one set of data with two sets of names, and you will
meet either one.

The queries look back one hour. If your requests are older, send a few more first, then wait a few minutes:

```bash
for i in 1 2 3 4 5; do
  curl --silent --output /dev/null --write-out "%{http_code} %{time_total}s\n" --request POST "https://$API_FQDN/process-document"
done
```


| In the workspace's Logs | In the Application Insights resource's Logs |
|---|---|
| `AppRequests`, `AppDependencies` | `requests`, `dependencies` |
| `TimeGenerated` | `timestamp` |
| `DurationMs` | `duration` |
| `OperationId`, `OperationName` | `operation_Id`, `operation_Name` |
| `AppRoleName` | `cloud_RoleName` |
| `ResultCode`, `Success`, `Name`, `ItemCount` | `resultCode`, `success`, `name`, `itemCount` |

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
| 10, 10b | `AppRequests` | How many requests per result code, most frequent first? 10b splits them by service. |
| 11 | `AppRequests` | How many failures per operation in the last 30 minutes? |
| 12 | `AppRequests` | The average request duration per service. |
| 13 | `AppRequests`, `AppDependencies` | The average dependency duration of failed requests, per operation: `where`, `join`, `summarize`. |
| 14 | `requests`, `dependencies` | The same questions as 10, 12 and 13, in the Application Insights resource's own table and column names. |
| 15 | `ContainerAppConsoleLogs_CL`, `ContainerLogV2`, `FunctionAppLogs` | One query over the logs of several services (a one-time analysis). |

Queries 1 to 13 and 15 run in the workspace's **Logs**. Query 14 runs from the Application Insights resource's **Logs**: open it
there, because those names do not exist in the workspace. Both naming forms are in use, so query 14 repeats queries 10, 12 and 13
in the resource form.

The SDK's own HTTP calls (it fetches its configuration, and looks for Azure metadata) are recorded as dependencies and exceptions
too, each in a trace of its own. Queries 4 and 6 are written so that they do not count them.

**Queries 10 to 13: the same few operators, put together.** Query 10 groups requests by result code (`summarize request_count =
count() by ResultCode`) and sorts on the count (`order by request_count desc`): one row per result code, most frequent first, not
one row per request and not an alphabetical list of codes. Run `AppRequests | take 5` first to see the rows it collapses. While
the backend is slow, 500 and 200 have about the same number. That is not half of the uploads working: both services record the
same upload, the api with 500 and the backend with 200. Query 10b shows it, because it also groups by `AppRoleName`. Query 11
filters with `where`, then counts per operation with `summarize`. Query 12 averages `DurationMs` per `AppRoleName`.
`sum(ItemCount)` counts events when sampling is on; `count()` counts only the stored rows. Queries 10 to 14 use `count()`: in
this demo you send requests one after another, so sampling drops nothing and the two give the same number.

Query 13 is the join, written in the order that keeps it cheap: start from the requests, cut them by time, keep only the failed
ones, then `join` the dependencies on `OperationId` (cut by time too, inside the subquery, and reduced to the two columns the
next step needs), and `summarize` last. Each filter shrinks the data before the join, so the join has less to match. The join
key is the trace ID, `on OperationId`. The join keeps every dependency of a failed request, including the calls that succeeded.
To average only the failed calls, add `| where Success == false` inside the subquery. Query 5 is cut the same way, on all three
of its sides.

**Query 15: one look at the logs of several services.** When logs sit in several tables, for example AKS, Container Apps and
Functions in one workspace, a one-time analysis is a KQL query in **Logs**. A workbook is for a report you keep and share, the
activity log records management operations on your resources (creating, changing, deleting), and a Python function would be code you
write and keep. The query cuts each table down to the same three columns first, because each names them differently (`PodName`,
`AppName`, `ContainerAppName_s`), and then puts the rows together with `union`. Only the Container Apps table has rows in this
workspace. `isfuzzy=true` lets `union` run when a table does not exist: each missing table gives a warning in the query status,
not an error.

Read the result of query 5 for the root cause: the api's request failed (500) after about a second; its call to the backend failed
after about the same time; the backend's own request ran about three seconds and succeeded. **Root cause: a backend timeout.** The
backend was not broken, it was slower than the api is willing to wait, and the console line from query 9 says the same:
`Read timed out. (read timeout=1)`.

To see slow and fast failures apart, after the next step, add `| order by ApiMs desc` as the last line of query 5.

Now make the backend fail instead of slow, and read the difference: the call comes back at once with 500, the backend's request
is the failed one, and query 6 lists a `RuntimeError`. Query 6 also lists the api's `HTTPError`, and the `ReadTimeout` of the
slow requests from before. One upload can record more than one error, so its numbers are not numbers of uploads.

```bash
az containerapp update --name backend --resource-group "$RESOURCE_GROUP" --set-env-vars BACKEND_MODE=fail
```

Put it back to normal when you are done:

```bash
az containerapp update --name backend --resource-group "$RESOURCE_GROUP" --set-env-vars BACKEND_MODE=ok
```

## Clean up

```bash
az group delete --name rg-demo-ai200-monitor --yes --no-wait
```

Use your own group's name if you passed one to `setup.sh`. While it exists, the container registry, the two container apps (one
replica of each is always running) and the Log Analytics workspace cost money; Log Analytics charges for the data it ingests, and
Application Insights data is billed through the workspace. Also remove `.venv` and `.env` from this folder when you are done.

**Coming back later?** `./setup.sh` makes the workspace, the images and the environment again. `./start-at.sh telemetry` or
`./start-at.sh traces` also deploys the two apps in the state the labs before yours leave them (the table above).
