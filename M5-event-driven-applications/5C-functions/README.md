# 5C · Azure Functions

This section builds a serverless document-processing API. One function accepts a document job over HTTP and answers with a job id.
A second one processes jobs as they arrive on a Service Bus queue. A third puts a job on that queue with an output binding. Each
is its own small function app: you run it on your machine, and you deploy the first one to Azure on the Flex Consumption plan,
with a Key Vault reference in its settings. A fourth app shows the other triggers and bindings (a Storage queue, a blob and a
timer), and the `deploy/` folder shows how a team deploys the app from a pipeline instead of a laptop. No real summarization
model: the triggers, bindings and settings are the point.

![What you build in this section: function apps with an HTTP trigger, an output binding and a Service Bus trigger, and one app deployed to Azure with a Key Vault reference](images/what-you-build.png)

A job looks like this:

```json
{"jobId": "job-101", "documentId": "doc-001", "operation": "summarize"}
```

## Starting state

Service Bus and Key Vault are taught in their own sections, so this one starts with a queue and a secret already made.
`setup.sh` makes them; everything about Azure Functions you create yourself, with the commands below.

`setup.sh` creates, in the resource group `rg-demo-ai200-m5-functions`:

| What | Name | Why |
|---|---|---|
| Service Bus namespace and queue | `sb-ai200-func-<random>`, queue `document-jobs` | the queue the trigger reads and the output binding writes |
| Key Vault with one secret | `kv-ai200fn-<random>`, secret `summarizer-api-key` | the Key Vault reference in the deploy lab (the value is random and is written nowhere) |
| Two roles for you | Azure Service Bus Data Owner on the namespace, Key Vault Secrets Officer on the vault | so the functions you run on your machine can send and receive as you, and so the script can store the secret |

You need:

- an Azure subscription, and the Azure CLI signed in as a user with `az login`
- [Azure Functions Core Tools](https://learn.microsoft.com/azure/azure-functions/functions-run-local) version 4 (`func`)
- Python 3.13
- [Visual Studio Code](https://code.visualstudio.com/) with the Azure Functions extension (the first lab installs it)
- Node.js, only if you run Azurite from npm instead of from VS Code

```bash
az login
./setup.sh
set -a; source .env; set +a
```

`setup.sh` takes optional arguments, `./setup.sh [resource-group] [location]`, and writes the names it made to `.env`. The
`set -a; source .env; set +a` line loads them into your shell; the commands below use them. If you made the resources yourself,
copy `.env.example` to `.env` and put your own names in it.

**The settings of each function app.** A function app reads its settings from `local.settings.json` on your machine and from
application settings in Azure. `local.settings.json` is not in this repository (it is git-ignored, because it often holds
secrets), so each lab below shows the values to put in your own. Run all commands from this folder unless a step starts with `cd`.

## Lectures

| Lecture | Files |
|---|---|
| Azure Functions: triggers and bindings | a concept with a short demo: [Azure Functions: triggers and bindings](#azure-functions-triggers-and-bindings), [functions/triggers-and-bindings/](functions/triggers-and-bindings/) |
| Set up Azure Functions in VS Code | [Set up Azure Functions in VS Code](#set-up-azure-functions-in-vs-code) |
| Build a document submission API using an HTTP trigger | [Build a document submission API](#build-a-document-submission-api-using-an-http-trigger), [functions/http-trigger/](functions/http-trigger/) |
| Hosting plans: Flex Consumption and alternatives | a concept: [Hosting plans](#hosting-plans-flex-consumption-and-alternatives) |
| Configure and deploy a function app, including a Key Vault reference | [Configure and deploy a function app](#configure-and-deploy-a-function-app-including-a-key-vault-reference), [functions/http-trigger/](functions/http-trigger/), [deploy/main.bicep](deploy/main.bicep), [deploy/main.bicepparam](deploy/main.bicepparam), [deploy/deploy-function.yml](deploy/deploy-function.yml) |
| Process a document job using a Service Bus trigger | [Process a document job](#process-a-document-job-using-a-service-bus-trigger), [functions/servicebus-trigger/](functions/servicebus-trigger/) |
| Queue a job using an output binding | [Queue a job](#queue-a-job-using-an-output-binding), [functions/servicebus-output/](functions/servicebus-output/) |

### Azure Functions: triggers and bindings

A function has exactly one **trigger**: the thing that wakes it. It can also have any number of **bindings**. An input binding
brings data to the function before it runs. An output binding takes what the function produces and writes it somewhere.
The function's code then holds no storage or messaging code: it receives a value and sets a value.

Six triggers are worth knowing:

| Trigger | What starts the function | Where you meet it |
|---|---|---|
| HTTP | A caller sends a request and waits for the answer. | `submit_job` in [functions/http-trigger/](functions/http-trigger/) |
| Timer | A schedule. | `tick` in [functions/triggers-and-bindings/](functions/triggers-and-bindings/) |
| Queue Storage | A message arrives on an Azure Storage queue. | `process` in [functions/triggers-and-bindings/](functions/triggers-and-bindings/) |
| Blob Storage | A blob appears in a container. | The input and output bindings below read and write blobs; the trigger itself is not built here. |
| Event Grid | An event arrives from Azure Event Grid, for example a blob was created. | The Event Grid section. A blob upload that must start processing at once, with no scanning, is the Event Grid trigger on the blob-created event. |
| Service Bus | A message arrives on a Service Bus queue or topic subscription. | `process_job` in [functions/servicebus-trigger/](functions/servicebus-trigger/) |

A change to a document in Azure Cosmos DB is a seventh trigger: the Cosmos DB trigger. When a document being written is
what starts the work, for example generating a new embedding, that is the trigger to pick. The Cosmos DB section builds it.

To pick the trigger, ask what starts the work. A caller waiting for an answer: HTTP. Background work taken from a queue:
Queue Storage or Service Bus. A fixed schedule: Timer.

The demo in [functions/triggers-and-bindings/](functions/triggers-and-bindings/) runs on your machine against Azurite and uses
no Azure resource. One HTTP function writes a job to a Storage queue with an output binding. A queue-triggered function reads
the job, reads `config/settings.json` from Blob Storage with an input binding, and writes `results/<documentId>.json` with a
blob output binding. A timer function logs every five minutes. Set it up like the first app (the next lab explains each step):
a virtual environment, `pip install -r requirements.txt`, and Azurite running. Its settings file is
`local.settings.json.example`:

```bash
cd functions/triggers-and-bindings
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp local.settings.json.example local.settings.json
```

```json
{
  "IsEncrypted": false,
  "Values": {
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "AzureWebJobsStorage": "UseDevelopmentStorage=true"
  }
}
```

With Azurite running, put the settings file where the input binding looks for it, in the container `config` of the local
storage account. `UseDevelopmentStorage=true` as the connection string makes the Azure CLI talk to Azurite on your machine
and nothing else:

```bash
az storage container create --connection-string "UseDevelopmentStorage=true" --name config
az storage blob upload --connection-string "UseDevelopmentStorage=true" --container-name config --name settings.json --file settings.json
```

Start the app:

```bash
func start
```

```
Functions:

	submit: [POST] http://localhost:7071/api/submit

	process: queueTrigger

	tick: timerTrigger
```

In a second terminal, send a job:

```bash
curl -i -X POST http://localhost:7071/api/submit \
  -H "Content-Type: application/json" \
  -d '{"documentId": "doc-001", "operation": "summarize"}'
```

The answer starts with `HTTP/1.1 202 Accepted`. In the `func start` terminal, `Executing 'Functions.process'` follows within a
second, with the reason `New queue message detected on 'doc-jobs'`, and the function logs the job and the settings it read:

```
Processing doc-001 (summarize) with settings {'summaryLength': 'short', 'language': 'en'}
```

The output binding wrote the result. List the blobs in the container `results`:

```bash
az storage blob list --connection-string "UseDevelopmentStorage=true" --container-name results --query "[].name" --output tsv
```

```
doc-001.json
```

The timer fires at every fifth minute of the clock and logs `The timer fired. Past due: False`.

The three functions answer three exam points. A queue-triggered function takes the work off the HTTP request, so the caller
does not wait for it, and the result is persisted in Storage. A blob input binding gives an HTTP-triggered function the
contents of a blob without any storage code in it: the HTTP trigger stays the trigger, and the input binding only supplies
data. And the same `host.json` has the `concurrency` block that the Service Bus lab explains.

### Set up Azure Functions in VS Code

Checks the tools, shows how VS Code makes a Functions project, and runs a function app on your machine.

Check Core Tools and Python:

```bash
func --version
python3.13 --version
```

`func --version` prints a 4.x version. If `func` is not found, install Core Tools: on macOS `brew tap azure/functions` then
`brew install azure-functions-core-tools@4`; on Windows and Linux, see the
[Core Tools install page](https://learn.microsoft.com/azure/azure-functions/functions-run-local). Or let VS Code do it: press
F1 and run **Azure Functions: Install or Update Core Tools**.

Install the VS Code extensions: Azure Functions, and Azurite (a local stand-in for the storage account every function app needs):

```bash
code --install-extension ms-azuretools.vscode-azurefunctions
code --install-extension Azurite.azurite
```

Create a project. In VS Code press F1 and run **Azure Functions: Create New Project...**, then choose: language `Python`, your
Python 3.13 interpreter, template `HTTP trigger`, a function name, authorization level `FUNCTION`. From a terminal, the same
project without the VS Code files is:

```bash
func init my-first-app --worker-runtime python --model V2
```

`func init` makes the project and fixes its language: `--worker-runtime python` is the part that says Python. A project has
one language, chosen here. `func init` does not add a function. `func new` adds one function to a project that exists, from a
template:

```bash
cd my-first-app
func new --template "Http Trigger" --name MyHttpTrigger --authlevel function
```

It prints that the function `MyHttpTrigger` was created from the `Http Trigger` template, and adds it to `function_app.py`.
`--authlevel` is the authorization level, which the template asks for if you leave the flag out. `func new --help` lists the
other options.

The new folder holds `function_app.py` (the functions, declared with decorators), `host.json` (settings for the whole app),
`local.settings.json` (your settings, local only) and `requirements.txt`. The folders in `functions/` were made this way and then
edited; you do not need to create one to follow the section.

Now run the first of them. It needs a virtual environment, its own `local.settings.json`, and Azurite running:

```bash
cd functions/http-trigger
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create `functions/http-trigger/local.settings.json`:

```json
{
  "IsEncrypted": false,
  "Values": {
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "AzureWebJobsStorage": "UseDevelopmentStorage=true",
    "SUMMARIZER_API_KEY": "a-local-test-value"
  }
}
```

`AzureWebJobsStorage` is the storage account the Functions runtime keeps its own records in. `UseDevelopmentStorage=true` points
it at Azurite, which only exists on your machine: never publish that value to Azure. Start Azurite in VS Code (F1, then
**Azurite: Start**), or from a terminal with `npm install -g azurite`, then `mkdir -p ~/azurite` and `azurite --silent --location ~/azurite`.
Then start the app, in a terminal where the virtual environment is active:

```bash
func start
```

The output lists the functions Core Tools found and where they listen:

```
Functions:

	config_check: [GET] http://localhost:7071/api/config-check

	submit_job: [POST] http://localhost:7071/api/jobs
```

Stop it with Ctrl+C.

### Build a document submission API using an HTTP trigger

[`functions/http-trigger/function_app.py`](functions/http-trigger/function_app.py) holds the API. `@app.route(route="jobs",
methods=["POST"])` makes `submit_job` answer `POST /api/jobs`. It reads the JSON body, rejects a body without `documentId` and
`operation` with a 400, and otherwise answers 202 Accepted with a new job id. `FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)`
means that in Azure a caller must send a function key. (The file also holds `config_check`, which the deploy lab uses.)

With `func start` still running in `functions/http-trigger`, open a second terminal and submit a job:

```bash
curl -i -X POST http://localhost:7071/api/jobs \
  -H "Content-Type: application/json" \
  -d '{"documentId": "doc-001", "operation": "summarize"}'
```

```
HTTP/1.1 202 Accepted
Content-Type: application/json

{"jobId": "job-90ca5c", "documentId": "doc-001", "operation": "summarize"}
```

The job id is random, so yours differs. The `func start` terminal logs `Accepted {...}` for each call. Send a body that is not
JSON, or leaves out `operation`, and the answer is `400 Bad Request`:

```bash
curl -i -X POST http://localhost:7071/api/jobs -H "Content-Type: application/json" -d '{"documentId": "doc-001"}'
```

No key was needed. When you run functions locally, authorization is disabled whatever level the trigger declares; after you
publish, the level is enforced.

**What the decorator says.** Read the two lines that matter in `submit_job`: `FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)`
and `methods=["POST"]`. The first means a caller must send a function key. The second means the function answers `POST` only: a
`GET` to the same address does not run it. In C# the same two facts sit in one attribute on the function's parameter:

```csharp
[HttpTrigger(AuthorizationLevel.Function, "post")] HttpRequest req
```

`AuthorizationLevel.Function` is the Python `AuthLevel.FUNCTION`, and `"post"` is the list of methods. A key can travel in
the query string, as `?code=<key>`, or in the `x-functions-key` header. The deploy lab calls the deployed app with the key, without
it, and with `GET`, so you can see each of these rules enforced.

**What the handler does.** `submit_job` does not echo the body back unchecked. It parses the JSON, rejects a body that is
not JSON or that has no `documentId` and `operation` with a 400, and only then builds the job. A handler that returned the
request body as it came, without looking at it, would return anything a caller sent.

**Why 202.** An HTTP response ends after at most 230 seconds on every hosting plan, whatever `functionTimeout` says: the
limit is on the load balancer, not on the function. A request that takes longer gets a 502 from the load balancer, and the
function keeps running with no way to answer. So a request that starts long work must not wait for it. The function
accepts the request, hands the work to a queue, and answers `202 Accepted` with a job id; a second function takes the job off
the queue (the Service Bus labs below). The caller can ask for the result later with the id.

**Retries.** A client that times out sends the same request again. If the handler makes a new random job id each time, the
retry makes a second job. Use the id of the request as the job id, and keep a durable record of the ids you accepted, so a retry
finds its job instead of creating another one. Service Bus can do the second part for you: with duplicate detection on the
queue and the request id as the `message_id`, the queue drops the second copy (the Service Bus section shows it). The same
idea, for any function that can run twice on the same input, is in
[Designing Azure Functions for identical input](https://learn.microsoft.com/azure/azure-functions/functions-idempotent).

### Hosting plans: Flex Consumption and alternatives

This lecture is a concept. The hosting plan decides how a function app scales, what it can run, and how long a run can take.
This table is from the Azure Functions hosting documentation:

| Plan | Code and containers | Timeout, default and maximum | Also |
|---|---|---|---|
| Flex Consumption | Linux code. Containers: a worker-only image, in preview. | 30 minutes, unbounded | Always-ready instances, virtual network integration, up to 1,000 instances. |
| Premium | Code on Windows, and code or containers on Linux. | 30 minutes, unbounded | Always-ready and pre-warmed instances, virtual network integration. Up to 100 instances on Windows and 20 to 100 on Linux. |
| Dedicated (App Service) | Code and containers. | 30 minutes, unbounded with Always On | Manual scale or autoscale. |
| Consumption (legacy) | Code on Windows. Linux is retired. No containers. | 5 minutes, 10 minutes | Up to 200 instances on Windows. |
| Azure Container Apps | Containers only. | 30 minutes, unbounded | Up to 1,000 replicas. |

Flex Consumption is the plan this section deploys to. It is the Linux code successor of the Consumption plan, which is now
legacy. A container image is a reason to leave it: choose Premium or Dedicated for a full custom image, or Container Apps.

One rule holds on every plan, and it is not in the table: **an HTTP response ends after 230 seconds at most**, whatever the
plan's timeout says. The timeout in the table is how long a function can run. A caller waiting on an HTTP response gives up
sooner.

Four questions to ask in the exam:

- A Windows app deployed as code, with event-driven scaling and requests of 1 to 10 minutes: Consumption, with
  `functionTimeout` in `host.json` raised from its default of 5 minutes to the 10-minute maximum. It is the plan with the
  highest instance limit among the Windows choices (200). Say that it is legacy now.
- A Linux app deployed as a custom container image, with event-driven scaling: Premium.
- Long-running work that must always be warm: Premium, or Flex Consumption with always-ready instances.
- An HTTP trigger that must answer in under four minutes however long the work is: accept, queue, answer `202`.

### Configure and deploy a function app, including a Key Vault reference

Creates a function app on the Flex Consumption plan, gives it an identity, lets that identity read the secret, points an
application setting at the secret with a Key Vault reference, and deploys the HTTP API. Flex Consumption is the pay-for-what-runs
serverless plan: with no always-ready instances, the app only costs money while it executes functions. First check that your
region supports it, and choose names. The storage account and the function app names must be unique in Azure, so they carry the
random `NAME_SUFFIX` from `.env`:

The order of the steps matters, and it is the order of a secure deployment:

1. Create the function app.
2. Assign the app an identity.
3. Grant that identity access to the vault.
4. Add the Key Vault references to the app's settings.
5. Deploy the code.

Each step needs the one before it. The identity belongs to the app, so it cannot exist before the app. The vault can grant
access only to an identity that exists. A reference resolves only once that identity can read the vault. And the code that
reads the setting should not start before the setting is there. The commands below follow this order, and each one is
numbered in a comment.

```bash
az functionapp list-flexconsumption-locations --query "sort_by(@, &name)[].{Region:name}" --output table
STORAGE_ACCOUNT="stai200fn$NAME_SUFFIX"
FUNCTION_APP="func-ai200-docs-$NAME_SUFFIX"
```

Every function app needs a storage account. Create one, then the app. `azure-functions` 2.x needs Python 3.13 or later, so the
app runs Python 3.13:

```bash
az storage account create --name "$STORAGE_ACCOUNT" --location "$LOCATION" \
  --resource-group "$RESOURCE_GROUP" --sku Standard_LRS --allow-blob-public-access false

# Step 1: create the function app
az functionapp create --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --storage-account "$STORAGE_ACCOUNT" --flexconsumption-location "$LOCATION" \
  --runtime python --runtime-version 3.13
```

The second command also creates an Application Insights resource in the same group, for the app's logs. Next, the app's
identity. The app itself holds no password: it signs in as itself and the resources it uses list what it may do.

```bash
# Step 2: assign the app an identity
az functionapp identity assign --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP"
PRINCIPAL_ID="$(az functionapp identity show --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --query principalId --output tsv)"
```

There are two kinds of managed identity. A **system-assigned** identity is part of the app: you turn it on for the app, and
it is deleted when the app is deleted, so the access it had goes with it. A **user-assigned** identity is an Azure resource of
its own: you create it, assign it to one or more apps, and it stays when an app is deleted. This lab uses the system-assigned
identity, because the access should end with the app. A Key Vault reference uses the app's system-assigned identity unless you
say otherwise.

Now the vault must let that identity read secrets. A Key Vault has two permission models, which you can see in the portal,
on the vault's **Access configuration** page:

| Model | How access is granted | What this identity needs |
|---|---|---|
| Azure role-based access control | A role assignment on the vault. | The **Key Vault Secrets User** role. |
| Vault access policy | An access policy on the vault. | The `get` permission on secrets. |

The lab's vault uses Azure RBAC (`setup.sh` created it with `--enable-rbac-authorization true`), so the grant is a role
assignment. On a vault that uses access policies, the same grant is a policy:

```bash
az keyvault set-policy --name "$KEY_VAULT_NAME" --object-id "$PRINCIPAL_ID" --secret-permissions get
```

Do not run that command on this vault. On a vault in RBAC mode an access policy has no effect: the identity still cannot read
the secret until it has a role. Match the grant to the vault's model.

```bash
# Step 3: grant the identity access to the vault
VAULT_ID="$(az keyvault show --resource-group "$RESOURCE_GROUP" --name "$KEY_VAULT_NAME" --query id --output tsv)"
az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role "Key Vault Secrets User" --scope "$VAULT_ID"
```

A role assignment can take up to 10 minutes to apply. Now the application setting. Its value is a Key Vault reference,
`@Microsoft.KeyVault(VaultName=<vault>;SecretName=<secret>)`, instead of the secret itself. The app's code reads
`SUMMARIZER_API_KEY` like any other setting and gets the secret's value. The code does not change:

```bash
# Step 4: add the Key Vault reference to the app settings
az functionapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --settings "SUMMARIZER_API_KEY=@Microsoft.KeyVault(VaultName=$KEY_VAULT_NAME;SecretName=$SECRET_NAME)"
az functionapp config appsettings list --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --query "[?name=='SUMMARIZER_API_KEY']"
```

The list shows the reference text, not the secret. Changing a setting restarts the app. Now deploy the code. `local.settings.json`
is not published (settings in it are not copied to Azure unless you ask), which is why the setting above had to be made in Azure:

```bash
# Step 5: deploy the code
cd functions/http-trigger
func azure functionapp publish "$FUNCTION_APP"
```

The command zips the project, builds it in Azure, and ends with `Deployment successful.` and the URL of each function. In Azure
a function key is required, and this command prints each URL with the key in `code=`:

```bash
func azure functionapp list-functions "$FUNCTION_APP" --show-keys
```

Treat these URLs like passwords. Copy the `config_check` URL into `CHECK_URL` and the `submit_job` URL into `JOB_URL`, then:

```bash
curl "$CHECK_URL"
curl -i -X POST "$JOB_URL" -H "Content-Type: application/json" -d '{"documentId": "doc-001", "operation": "summarize"}'
```

```
{"SUMMARIZER_API_KEY": "arrived"}
```

`config_check` never returns the value. It reports `arrived` once the reference resolved. If a reference cannot be resolved, the
app receives the reference text itself, and `config_check` says `missing`. The usual causes are a missing role (or one that has
not applied yet), a secret that does not exist, or a typo in the reference. In the portal, open the app setting from the
function app's environment variables: its dialog shows the reference's status.

The same Key Vault reference works on any plan that supports it, a Premium app included: the app needs an identity, and the
vault needs to grant it read access.

#### The function key

`submit_job` has the authorization level `FUNCTION`, which the local host ignored. Now call the deployed app three ways. Get
the host name and a function key first (treat the key like a password):

```bash
FUNCTION_URL="https://$(az functionapp show --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --query defaultHostName --output tsv)"
FUNCTION_KEY="$(az functionapp function keys list --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --function-name submit_job --query default --output tsv)"
BODY='{"documentId": "doc-001", "operation": "summarize"}'
```

```bash
# No key
curl -i -X POST "$FUNCTION_URL/api/jobs" -H "Content-Type: application/json" -d "$BODY"

# With the key, in the query string
curl -i -X POST "$FUNCTION_URL/api/jobs?code=$FUNCTION_KEY" -H "Content-Type: application/json" -d "$BODY"

# With the key, in a header
curl -i -X POST "$FUNCTION_URL/api/jobs" -H "x-functions-key: $FUNCTION_KEY" -H "Content-Type: application/json" -d "$BODY"

# The right key, the wrong method
curl -i "$FUNCTION_URL/api/jobs?code=$FUNCTION_KEY"
```

Read the status line of each answer. The call with no key is refused before your function runs: the status is in the 4xx
range, and your function does not run. The two calls with the key answer `202 Accepted` with a job. The `GET` is refused too, even with the key, because the route allows `POST` only. This is the behavior the two lines
in the decorator promised.

A deployment replaces everything that was in a function app, so one app holds one project. The next two labs run on your machine.
To run them in Azure, create another function app with the commands above (a new `FUNCTION_APP` name and its own storage account)
and follow the Azure steps in each lab.

#### Deploy from a pipeline, not from the laptop

This lab deploys with the Azure CLI and Core Tools, from your own machine, because that is the quickest way to see each piece.
A team that must not deploy from a laptop or a terminal (the rule in many companies) does both parts, the infrastructure and
the code, from a pipeline. With GitHub Actions the pipeline is a workflow file in the repository. The example here is not
active: it is in [deploy/](deploy/), not in a `.github/workflows` folder, and it is meant to be read.

- [deploy/main.bicep](deploy/main.bicep) is the function app of this lab as Bicep: the storage account, the Flex Consumption plan,
  the app with its system-assigned identity, the **Key Vault Secrets User** role assignment on the vault, and the application
  setting with the Key Vault reference. The resources depend on each other in the order of the five steps above.
  [deploy/main.bicepparam](deploy/main.bicepparam) holds the values.
- [deploy/deploy-function.yml](deploy/deploy-function.yml) runs on a push to `main`. It signs in with OpenID Connect
  (`azure/login`), so there is no password or key in GitHub. It deploys the Bicep file with `azure/bicep-deploy`, and then, in a
  second job that waits for the first, deploys the code with `Azure/functions-action`.

The pipeline's identity is a user-assigned managed identity with a federated credential for the repository. It needs the
Contributor role on the resource group, and, because `main.bicep` assigns roles, the right to create role assignments there too.
Its client ID, the tenant ID and the subscription ID are stored as GitHub secrets: they identify the identity, and the token the
workflow gets from GitHub is what proves it. The answer to "how do we deploy without anyone deploying from their laptop" is
GitHub Actions running the Bicep deployment and the code deployment, with a scoped identity.

### Process a document job using a Service Bus trigger

[`functions/servicebus-trigger/function_app.py`](functions/servicebus-trigger/function_app.py) runs `process_job` for every job
that lands on the `document-jobs` queue. `@app.service_bus_queue_trigger(arg_name="msg", queue_name="document-jobs",
connection="ServiceBusConnection")` declares the trigger. `connection` is not a connection string: it is the prefix of the
settings that tell the runtime how to connect. With an identity, the only setting is `ServiceBusConnection__fullyQualifiedNamespace`
(the double underscore is read as a colon, so it is the `fullyQualifiedNamespace` property of `ServiceBusConnection`).

If the function finishes, the runtime completes the message. If it raises, the runtime abandons it, Service Bus delivers it again,
and after the queue's maximum delivery count (10 by default) Service Bus moves it to the dead-letter queue. `process_job`
raises for an operation other than `summarize`, so you can watch both.

Get the namespace address for your settings:

```bash
echo "$SERVICEBUS_NAMESPACE.servicebus.windows.net"
```

Create `functions/servicebus-trigger/local.settings.json` with it, then set up and start the app as in the first lab (virtual
environment, `pip install -r requirements.txt`, Azurite running):

```json
{
  "IsEncrypted": false,
  "Values": {
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "AzureWebJobsStorage": "UseDevelopmentStorage=true",
    "ServiceBusConnection__fullyQualifiedNamespace": "<your-namespace>.servicebus.windows.net"
  }
}
```

```bash
cd functions/servicebus-trigger
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
func start
```

Locally there is no managed identity, so the runtime uses your developer identity: the account you signed in with, which
`setup.sh` gave the Data Owner role on the namespace. In the portal, open the queue, choose **Service Bus Explorer**, then **Send
messages**. Choose content type `Application/Json` and send:

```json
{"jobId": "job-101", "documentId": "doc-001", "operation": "summarize"}
```

The `func start` terminal shows `Summarizing doc-001 for job job-101` between the `Executing 'Functions.process_job'` and
`Executed 'Functions.process_job' (Succeeded` lines, and the queue's active message count returns to 0. Now send a job that
cannot be processed:

```json
{"jobId": "job-102", "documentId": "doc-002", "operation": "translate"}
```

`process_job` raises, the execution is logged as `Failed`, and the message comes back. After the tenth delivery it leaves the
queue: peek the **DeadLetter** sub-queue in Service Bus Explorer, where its dead-letter reason is `MaxDeliveryCountExceeded`.

#### Dynamic concurrency

By default each instance of the app handles a fixed number of messages at once. With dynamic concurrency the host learns the
right number. Concurrency starts at one for each function, and the host raises it while the instance is healthy and lowers
it when the instance is overloaded. You turn it on in `host.json`, the file with the settings for the whole app. This folder's
[`host.json`](functions/servicebus-trigger/host.json) has the block:

```json
"concurrency": {
  "dynamicConcurrencyEnabled": true,
  "snapshotPersistenceEnabled": true
}
```

Dynamic concurrency is off until you set it. It supports Queue Storage, Service Bus and supported Blob Storage trigger configurations. It does
not apply to an HTTP or a timer trigger. The host manages the concurrency of each function separately, so one busy function
does not take the number from another. The setting belongs in `host.json`: not in `function.json`, which describes one
function's bindings, and not in `local.settings.json`, which holds your local settings. `snapshotPersistenceEnabled` lets the host
remember what it learned across restarts. The Queue Storage trigger in [functions/triggers-and-bindings/](functions/triggers-and-bindings/)
has the same block in its `host.json`, and it is the same idea with a Storage queue.

**In Azure.** The deployed app's identity needs a role on the namespace and the connection settings. The role for a trigger is
**Azure Service Bus Data Receiver**. After creating a second function app and its identity as in the deploy lab (here, `FUNCTION_APP` is
the new app and `PRINCIPAL_ID` is its identity):

```bash
NAMESPACE_ID="$(az servicebus namespace show --resource-group "$RESOURCE_GROUP" --name "$SERVICEBUS_NAMESPACE" \
  --query id --output tsv)"
az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role "Azure Service Bus Data Receiver" --scope "$NAMESPACE_ID"
az functionapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --settings "ServiceBusConnection__fullyQualifiedNamespace=$SERVICEBUS_NAMESPACE.servicebus.windows.net" \
             "ServiceBusConnection__credential=managedidentity"
cd functions/servicebus-trigger
func azure functionapp publish "$FUNCTION_APP"
```

`ServiceBusConnection__credential=managedidentity` tells the runtime to use the app's managed identity. Leave it out of
`local.settings.json`. Data Receiver is enough to run the trigger. For accurate scaling decisions the identity needs the **Azure
Service Bus Data Owner** role (or a custom role that includes `Microsoft.ServiceBus/namespaces/*/read`); without it the extension
falls back, with no error, to less accurate estimates of how many messages wait.

### Queue a job using an output binding

[`functions/servicebus-output/function_app.py`](functions/servicebus-output/function_app.py) is the HTTP API again, with one
change: instead of only answering, it puts the job on the queue. `@app.service_bus_queue_output(arg_name="msg",
queue_name="document-jobs", connection="ServiceBusConnection")` declares the binding, and the function receives it as a
parameter, `msg: func.Out[str]`. `msg.set(json.dumps(job))` is the whole send: the runtime writes the message when the function
returns. The queue must already exist, and the connection uses the same `ServiceBusConnection__fullyQualifiedNamespace`
setting.

Create `functions/servicebus-output/local.settings.json`:

```json
{
  "IsEncrypted": false,
  "Values": {
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "AzureWebJobsStorage": "UseDevelopmentStorage=true",
    "ServiceBusConnection__fullyQualifiedNamespace": "<your-namespace>.servicebus.windows.net"
  }
}
```

Set up and start it as before, in its own terminal:

```bash
cd functions/servicebus-output
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
func start
```

Submit a job:

```bash
curl -i -X POST http://localhost:7071/api/jobs \
  -H "Content-Type: application/json" \
  -d '{"documentId": "doc-003", "operation": "summarize"}'
```

The answer is `202 Accepted` with the job and its id, as before. In the portal, open the queue in **Service Bus Explorer**, choose
**Peek Mode** and peek from the start: the job is on the queue. To watch it processed, stop this app and start the trigger from
the previous lab (or start it on another port with `func start --port 7072` while this one runs): it receives the job and logs
`Summarizing doc-003`.

The same pattern, with a Storage queue instead of Service Bus, is the `submit` function of the
[triggers-and-bindings demo](#azure-functions-triggers-and-bindings). There the queue-triggered function that takes the job
also persists a result to Blob Storage with a blob output binding: queue the work, process it in a second function, and keep
the result in Storage.

**In Azure.** The role for an output binding is **Azure Service Bus Data Sender**; everything else is as in the trigger lab (a
function app of its own, the two settings, `func azure functionapp publish`):

```bash
az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role "Azure Service Bus Data Sender" --scope "$NAMESPACE_ID"
```

### Teaching checkpoints: trigger, binding, reliability, and hosting

- The HTTP-only project issues a receipt but does not publish to a queue. The Service Bus output-binding project connects the HTTP request to the worker. Neither project performs model inference or implements durable request deduplication. Use a stable request ID with an atomic durable claim/result in a production design.
- The separate triggers-and-bindings project demonstrates HTTP -> Storage queue -> queue-triggered worker, with Blob input for settings and Blob output for results. A different function could combine an HTTP trigger and a Blob input binding to read a blob synchronously; the input binding does not trigger it. For a real document upload, persist the document before enqueueing its reference, and persist the job result separately.
- Initializing a Functions project (`func init`) and adding a function (`func new`) are separate. The actual lab opens the provided Python v2 model project. Local Core Tools normally bypasses function-key enforcement; check hosted auth independently, using `x-functions-key` without recording the key.
- The legacy Windows Consumption default/maximum execution durations are 5/10 minutes; `functionTimeout` configures execution subject to plan limits. The approximately 230-second HTTP response limit is independent. Premium can host a custom Linux Functions image with event-driven scaling; Functions on Container Apps is another option. Flex is the code-deployment baseline here.
- Enable the app identity first, then grant vault access using the vault's authorization model: Key Vault Secrets User for RBAC, or secret Get for access policies. A user-assigned identity has a separate lifecycle; configure `keyVaultReferenceIdentity` if it is the identity selected for references. The OIDC sample workflow is a deployment illustration, not executed proof.
- `dynamicConcurrencyEnabled` and `snapshotPersistenceEnabled` configure supported per-instance trigger concurrency (supported Service Bus, Queue Storage and Blob Storage trigger configurations); they are not HTTP/Timer settings and do not set replica counts.

References: [Functions hosting and timeouts](https://learn.microsoft.com/azure/azure-functions/functions-scale), [Dynamic concurrency](https://learn.microsoft.com/azure/azure-functions/functions-concurrency), [Key Vault references](https://learn.microsoft.com/azure/app-service/app-service-key-vault-references).

## Clean up

```bash
az group delete --name rg-demo-ai200-m5-functions --yes --no-wait
```

Cost while it exists: a Standard Service Bus namespace has a base charge. The function app on Flex Consumption costs only while
it runs functions, and the storage account and Application Insights are billed by what they hold and receive. Stop the local
`func start` processes and Azurite too.
