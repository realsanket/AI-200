# 5C · Azure Functions

This section builds a serverless document-processing API. One function accepts a document job over HTTP and answers with a job id.
A second one processes jobs as they arrive on a Service Bus queue. A third puts a job on that queue with an output binding. Each
is its own small function app: you run it on your machine, and you deploy the first one to Azure on the Flex Consumption plan,
with a Key Vault reference in its settings. No real summarization model: the triggers, bindings and settings are the point.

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
| Azure Functions: triggers and bindings | no files: a concept |
| Set up Azure Functions in VS Code | [Set up Azure Functions in VS Code](#set-up-azure-functions-in-vs-code) |
| Build a document submission API using an HTTP trigger | [functions/http-trigger/](functions/http-trigger/) |
| Hosting plans: Flex Consumption and alternatives | no files: a concept |
| Configure and deploy a function app, including a Key Vault reference | [Configure and deploy a function app](#configure-and-deploy-a-function-app-including-a-key-vault-reference), [functions/http-trigger/](functions/http-trigger/) |
| Process a document job using a Service Bus trigger | [functions/servicebus-trigger/](functions/servicebus-trigger/) |
| Queue a job using an output binding | [functions/servicebus-output/](functions/servicebus-output/) |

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

### Configure and deploy a function app, including a Key Vault reference

Creates a function app on the Flex Consumption plan, gives it an identity, lets that identity read the secret, points an
application setting at the secret with a Key Vault reference, and deploys the HTTP API. Flex Consumption is the pay-for-what-runs
serverless plan: with no always-ready instances, the app only costs money while it executes functions. First check that your
region supports it, and choose names. The storage account and the function app names must be unique in Azure, so they carry the
random `NAME_SUFFIX` from `.env`:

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

az functionapp create --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --storage-account "$STORAGE_ACCOUNT" --flexconsumption-location "$LOCATION" \
  --runtime python --runtime-version 3.13
```

The second command also creates an Application Insights resource in the same group, for the app's logs. Next, the app's
identity. The app itself holds no password: it signs in as itself and the resources it uses list what it may do.

```bash
az functionapp identity assign --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP"
PRINCIPAL_ID="$(az functionapp identity show --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --query principalId --output tsv)"
```

A Key Vault reference uses the app's system-assigned identity, and the vault (which uses Azure RBAC) must give that identity the
**Key Vault Secrets User** role:

```bash
VAULT_ID="$(az keyvault show --resource-group "$RESOURCE_GROUP" --name "$KEY_VAULT_NAME" --query id --output tsv)"
az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role "Key Vault Secrets User" --scope "$VAULT_ID"
```

A role assignment can take up to 10 minutes to apply. Now the application setting. Its value is a Key Vault reference,
`@Microsoft.KeyVault(VaultName=<vault>;SecretName=<secret>)`, instead of the secret itself. The app's code reads
`SUMMARIZER_API_KEY` like any other setting and gets the secret's value:

```bash
az functionapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --settings "SUMMARIZER_API_KEY=@Microsoft.KeyVault(VaultName=$KEY_VAULT_NAME;SecretName=$SECRET_NAME)"
az functionapp config appsettings list --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --query "[?name=='SUMMARIZER_API_KEY']"
```

The list shows the reference text, not the secret. Changing a setting restarts the app. Now deploy the code. `local.settings.json`
is not published (settings in it are not copied to Azure unless you ask), which is why the setting above had to be made in Azure:

```bash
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

A deployment replaces everything that was in a function app, so one app holds one project. The next two labs run on your machine.
To run them in Azure, create another function app with the commands above (a new `FUNCTION_APP` name and its own storage account)
and follow the Azure steps in each lab.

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

**In Azure.** The role for an output binding is **Azure Service Bus Data Sender**; everything else is as in the trigger lab (a
function app of its own, the two settings, `func azure functionapp publish`):

```bash
az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role "Azure Service Bus Data Sender" --scope "$NAMESPACE_ID"
```

## Clean up

```bash
az group delete --name rg-demo-ai200-m5-functions --yes --no-wait
```

Cost while it exists: a Standard Service Bus namespace has a base charge. The function app on Flex Consumption costs only while
it runs functions, and the storage account and Application Insights are billed by what they hold and receive. Stop the local
`func start` processes and Azurite too.
