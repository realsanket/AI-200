# AI-200: Developing AI Cloud Solutions on Azure

The code for the AI-200 video course. Each section of the course has its own folder here: a README, a few small Python files,
and the commands its lectures type. The examples are small on purpose; each one shows one idea.

Not affiliated with or endorsed by Microsoft.

**New here?** Start with [M0-start-here](M0-start-here/): what you need, how a section works, and how to keep costs low.

![AI-200 in one picture: start here, then six modules in the order you learn them: build and deploy containers, security and configuration, data for AI, events and serverless, container orchestration, and monitoring, each with its sections](M0-start-here/images/ai-200-in-one-picture.png)

## The course

| Module | Sections |
|---|---|
| [M0 · Start here](M0-start-here/) | what you need before the first lab |
| [M1 · Build and deploy containerized applications](M1-build-and-deploy/) | [1A Docker foundations](M1-build-and-deploy/1A-docker/) · [1B Azure Container Registry](M1-build-and-deploy/1B-container-registry/) · [1C Containers on Azure App Service](M1-build-and-deploy/1C-app-service/) · [1D ACR Tasks and automated image builds](M1-build-and-deploy/1D-acr-tasks/) |
| [M2 · Secure and configure Azure applications](M2-security-and-configuration/) | [2A Azure Key Vault](M2-security-and-configuration/2A-key-vault/) · [2B Azure App Configuration](M2-security-and-configuration/2B-app-configuration/) |
| [M3 · Develop AI solutions using Azure data services](M3-data-for-ai/) | [3A Azure Cosmos DB for NoSQL](M3-data-for-ai/3A-cosmos-db/) · [3B Embeddings and vector search](M3-data-for-ai/3B-vector-search/) · [3C Azure Database for PostgreSQL](M3-data-for-ai/3C-postgresql/) · [3D Azure Managed Redis](M3-data-for-ai/3D-managed-redis/) · [3E choosing the right data service](M3-data-for-ai/README.md#choosing-the-right-data-service) |
| [M4 · Event-driven and serverless AI applications](M4-event-driven-applications/) | [4A Azure Service Bus](M4-event-driven-applications/4A-service-bus/) · [4B Azure Functions](M4-event-driven-applications/4B-functions/) · [4C Azure Event Grid](M4-event-driven-applications/4C-event-grid/) |
| [M5 · Container orchestration and scaling](M5-container-orchestration/) | [5A Azure Container Apps](M5-container-orchestration/5A-container-apps/), with [event-driven scaling with KEDA](M5-container-orchestration/5A-container-apps/keda/) · [5B Azure Kubernetes Service](M5-container-orchestration/5B-aks/) · [5C choosing the right container hosting service](M5-container-orchestration/README.md#choosing-the-right-container-hosting-service) |
| [M6 · Monitor and troubleshoot Azure applications](M6-monitor-and-troubleshoot/) | [6A Azure Monitor and Log Analytics, 6B OpenTelemetry and Application Insights, 6C troubleshooting with KQL](M6-monitor-and-troubleshoot/6A-observability/) (one folder) |

## Every section stands on its own

You can start any section without having done the ones before it, and without keeping anything from them in Azure.

- **Its resource group.** 1B, 1C and 1D share one resource group, `rg-demo-ai200-m1-acr`, with one registry and one web app.
  From M2 on, each section creates everything in its own group, `rg-demo-ai200-<topic>`, and deletes it at the end.
- **Its starting state, ready in one command.** A section that starts from something another section teaches (a registry that
  already holds an image, a web app that already runs) has a `setup.sh` that makes it. The thing the section teaches is never in
  the script: you create it yourself, with the commands in the README. To start in the middle of a section, use its `start-at.sh`.
  Both also bring you back after you deleted the group.
- **Its own copy of the code.** The small web app of the container sections is copied into each of them, so no section reads
  another's files. 1C and 1D still use what 1B made in Azure when it is there, and make it when it is not.

Inside a section:

| File | What it is |
|---|---|
| `README.md` | the starting state, the section's lectures in order, the commands each lab types, and the clean-up |
| `setup.sh` | only when the section starts from something made earlier: `./setup.sh [resource-group] [location]` |
| `start-at.sh` | only in some sections: makes what the labs before yours make, so you can start in the middle (the README has the table) |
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
| `m1-build-and-deploy` | `1a-docker` · `1b-container-registry` · `1c-app-service` · `1d-acr-tasks` |
| `m2-security-and-configuration` | `2a-key-vault` · `2b-app-configuration` |
| `m3-data-for-ai` | `3a-cosmos-db` · `3b-vector-search` · `3c-postgresql` · `3d-managed-redis` |
| `m4-event-driven-applications` | `4a-service-bus` · `4b-functions` · `4c-event-grid` |
| `m5-container-orchestration` | `5a-container-apps` (with `keda/`) · `5b-aks` |
| `m6-monitor-and-troubleshoot` | `6a-observability` |

1C and 1D continue with what the sections before them made, so `1c-app-service` also has 1B, and `1d-acr-tasks` has 1B and 1C.

On a section branch, the links on this page to other sections lead to folders that are only on `main`.

## Signing in

Every script signs in with your Azure CLI sign-in (`az login`) through `DefaultAzureCredential`, and a deployed app signs in with
its managed identity, so no file here holds a key or a password. Where a service needs a role for that, the section's README
gives the role assignment.

## Cost

The labs create real resources in your subscription, and some of them cost money while they exist, even when nothing uses
them (an AKS cluster's nodes, an App Service plan, a database server). Every section's README ends with its clean-up. When you
are done with a section, delete its resource group (for 1B, 1C and 1D, deleting their one group removes all three):

```bash
az group delete --name <the-section-resource-group> --yes --no-wait
```

## The exam

The course follows a learning order, not the order of the study guide. Every skill of the exam is in it:

| Exam domain | Where the course teaches it |
|---|---|
| Develop containerized solutions on Azure | M1, M5 |
| Develop AI solutions by using Azure data management services | M3 |
| Connect to and consume Azure services | M4 |
| Secure, monitor, and troubleshoot Azure solutions | M2, M6 |

## Licence

[MIT](LICENSE)
