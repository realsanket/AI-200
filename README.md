# AI-200: Developing AI Cloud Solutions on Azure

The code for the AI-200 video course. Each section of the course has its own folder here: a README, a few small Python files,
and the commands its lectures type. The examples are small on purpose; each one shows one idea.

Not affiliated with or endorsed by Microsoft.

**New here?** Start with [M0-start-here](M0-start-here/): what you need, how a section works, and how to keep costs low.

![AI-200 in one picture: six modules, from containers and Azure App Service to secrets, data services, events and monitoring, each with the sections it builds](M0-start-here/images/ai-200-in-one-picture.png)

## The course

| Module | Sections |
|---|---|
| [M0 · Start here](M0-start-here/) | what you need before the first lab |
| [M1 · Build and deploy containerized applications](M1-build-and-deploy/) | [1A Containers and Docker](M1-build-and-deploy/1A-docker/) · [1B Azure Container Registry and ACR Tasks](M1-build-and-deploy/1B-container-registry/) · [1C Containers on Azure App Service](M1-build-and-deploy/1C-app-service/) |
| [M2 · Secure and configure Azure applications](M2-security-and-configuration/) | [2A Azure Key Vault](M2-security-and-configuration/2A-key-vault/) · [2B Azure App Configuration](M2-security-and-configuration/2B-app-configuration/) |
| [M3 · Container orchestration and scaling](M3-container-orchestration/) | [3A Azure Container Apps](M3-container-orchestration/3A-container-apps/) · [3B Azure Kubernetes Service](M3-container-orchestration/3B-aks/) |
| [M4 · Develop AI solutions using Azure data services](M4-data-for-ai/) | [4A Azure Cosmos DB for NoSQL](M4-data-for-ai/4A-cosmos-db/) · [4B Embeddings and vector search](M4-data-for-ai/4B-vector-search/) · [4C Azure Database for PostgreSQL](M4-data-for-ai/4C-postgresql/) · [4D Azure Managed Redis](M4-data-for-ai/4D-managed-redis/) · [choosing the right data service](M4-data-for-ai/README.md#choosing-the-right-data-service) |
| [M5 · Event-driven and serverless AI applications](M5-event-driven-applications/) | [5A Azure Service Bus](M5-event-driven-applications/5A-service-bus/) · [5B Event-driven scaling with KEDA](M5-event-driven-applications/5B-keda/) · [5C Azure Functions](M5-event-driven-applications/5C-functions/) · [5D Azure Event Grid](M5-event-driven-applications/5D-event-grid/) |
| [M6 · Monitor and troubleshoot Azure applications](M6-monitor-and-troubleshoot/) | [6A Azure Monitor, OpenTelemetry and KQL](M6-monitor-and-troubleshoot/6A-observability/) |

## Every section stands on its own

You can start any section without having done the ones before it, and without keeping anything from them in Azure.

- **Its own resource group.** Each section creates everything in its own group, `rg-demo-ai200-<module>-<topic>`, and deletes it at
  the end.
- **Its starting state, ready in one command.** A section that starts from something another section teaches (a registry that
  already holds an image, a web app that already runs) has a `setup.sh` that makes it. The thing the section teaches is never in
  the script: you create it yourself, with the commands in the README.
- **Its own copy of the code.** The small web app of the container sections is copied into each of them, so no section reads
  another's files.

Inside a section:

| File | What it is |
|---|---|
| `README.md` | the starting state, the section's lectures in order, the commands each lab types, and the clean-up |
| `setup.sh` | only when the section starts from something made earlier: `./setup.sh [resource-group] [location]` |
| `.env.example` | the settings the scripts read: copy it to `.env` and fill it in (`.env` never leaves your machine) |
| `requirements.txt` | the Python packages, pinned |
| `01-….py`, `02-….py` | one file per idea, in the order of the lectures, each run on its own |

## Branches: just the section you need

`main` has every section. Each module and each section also has a branch of its own that holds only its files (with this page
and M0), so you can take exactly what a lecture uses:

```bash
git clone --branch 1a-docker --single-branch https://github.com/realsanket/AI-200.git
```

Or open the branch on GitHub and choose **Code > Download ZIP**. The files sit at the same path as on `main`, so every command
in a section's README works the same.

| Module branch | Section branches |
|---|---|
| `m0-start-here` | this page and M0 only |
| `m1-build-and-deploy` | `1a-docker` · `1b-container-registry` · `1c-app-service` |
| `m2-security-and-configuration` | `2a-key-vault` · `2b-app-configuration` |
| `m3-container-orchestration` | `3a-container-apps` · `3b-aks` |
| `m4-data-for-ai` | `4a-cosmos-db` · `4b-vector-search` · `4c-postgresql` · `4d-managed-redis` |
| `m5-event-driven-applications` | `5a-service-bus` · `5b-keda` · `5c-functions` · `5d-event-grid` |
| `m6-monitor-and-troubleshoot` | `6a-observability` |

On a section branch, the links on this page to other sections lead to folders that are only on `main`.

## Signing in

Every script signs in with your Azure CLI sign-in (`az login`) through `DefaultAzureCredential`, and a deployed app signs in with
its managed identity, so no file here holds a key or a password. Where a service needs a role for that, the section's README
gives the role assignment.

## Cost

The labs create real resources in your subscription, and some of them cost money while they exist, even when nothing uses
them (an AKS cluster's nodes, an App Service plan, a database server). Every section's README ends with its clean-up. When you
are done with a section, delete its resource group:

```bash
az group delete --name <the-section-resource-group> --yes --no-wait
```

## The exam

The course follows a learning order, not the order of the study guide. Every skill of the exam is in it:

| Exam domain | Where the course teaches it |
|---|---|
| Develop containerized solutions on Azure | M1, M3, and 5B (scaling on a queue) |
| Develop AI solutions by using Azure data management services | M4 |
| Connect to and consume Azure services | M5 |
| Secure, monitor, and troubleshoot Azure solutions | M2, M6 |

## Licence

[MIT](LICENSE)
