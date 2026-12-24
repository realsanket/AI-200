# M0 · Start here

What you need before the first lab, how the sections of this repository work, and how to keep your Azure costs low.

![AI-200 in one picture: start here, then six modules in the order you learn them: build and deploy containers, security and configuration, data for AI, events and serverless, container orchestration, and monitoring, each with its sections](images/ai-200-in-one-picture.png)

## Lectures

| Lecture | Files |
|---|---|
| Welcome: AI-200 in one picture | no files: a concept |
| Before you start AI-200: what you should know and set up | this page |

## What you should already know

- **Python basics:** functions, installing a package with `pip`, and a virtual environment (`python -m venv .venv`).
- **HTTP and JSON:** a client sends a request, a server sends back a response, and the data is often JSON.
- **Azure basics:** the Azure portal, a subscription, a resource group, the Azure CLI, Microsoft Entra ID (who you are) and Azure
  RBAC (what you may do, through a role assigned at a scope).

You do not need Docker, Kubernetes, databases or AI yet: the course teaches them.

## What you need

- **An Azure subscription.** A free account works to start; its credit and its limits are on the
  [Azure free account page](https://azure.microsoft.com/free/). One catch: Azure Container Registry task runs (`az acr build`,
  `az acr run`) are paused on Azure free credits. The build labs of 1D need a pay-as-you-go subscription (you can still watch them);
  1B and 1C work without it, and a `setup.sh` that builds an image falls back to Docker on your machine (so have Docker running).
- **The [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli)** (`az`), signed in with `az login`.
- **A Bash shell.** macOS and Linux have one; on Windows, use WSL or Azure Cloud Shell.

Each tool below is set up in the section that first needs it:

| Tool | First needed in |
|---|---|
| Python 3.13, VS Code and Docker | [1A Docker foundations](../M1-build-and-deploy/1A-docker/) |
| Git and a GitHub account | [1D ACR Tasks and automated image builds](../M1-build-and-deploy/1D-acr-tasks/) |
| `kubectl` (`az aks install-cli` installs it) | [5B Azure Kubernetes Service](../M5-container-orchestration/5B-aks/) |
| Azure Functions Core Tools | [4B Azure Functions](../M4-event-driven-applications/4B-functions/) |

Before a lab, check which subscription the CLI uses:

```bash
az account show --query name --output tsv
az account set --subscription "<your subscription name>"   # only if it is not the one you want
```

## The order

The modules tell one story: containers (M1), secrets and configuration (M2), data for AI (M3), events and serverless (M4), container
orchestration (M5) and monitoring (M6).

## How a section works

You can start at any section, and you never need to keep resources from an earlier one. 1B, 1C and 1D build on each other and share
one resource group, registry and web app; 1C and 1D each have a `setup.sh` that makes what is missing. From M2 on, every section
has its own resource group.

1. **Read its README.** It says what the section starts from, which file each lecture uses, and the commands to type.
2. **Run its `setup.sh`, if it has one.** It makes the starting state in the section's resource group (for example, a
   registry that already holds an image), and writes the names the scripts need into `.env`. It never makes the thing the
   section teaches. To start with a later lab, run `start-at.sh` instead, where the section has one: its README says with which
   word.
3. **Make a virtual environment** and install the section's packages:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env   # then fill in the values
   ```

4. **Follow the lectures**, one file or one README part at a time.
5. **Delete the resource group** at the end (below).

## Keeping costs low: create, learn, delete

- **A section's resources live in one resource group** (1B, 1C and 1D share one, `rg-demo-ai200-m1-acr`). Deleting the group
  deletes everything in it, and it cannot be undone:

  ```bash
  az group delete --name <the-section-resource-group> --yes --no-wait
  ```

- **Delete, don't just stop.** Some resources cost money while they exist, even when nothing uses them: an AKS cluster's nodes,
  an App Service plan, a database server.
- **A budget alert warns you; it does not stop anything.** Cost Management sends the alert when your cost passes a threshold, and
  your resources keep running. Set one up as a warning, and still delete each group when you are done.
- **Azure Cloud Shell keeps a storage account** for its files, in a group of its own. It is small, but it is not in any section's
  group.
- **Getting back is one command.** A section that starts from something has a `setup.sh`, and most have a `start-at.sh`: run it
  again after you deleted the group. Each section's README says which. If the group is still there, the script uses what it finds in it
  and makes no second copy. A `start-at.sh` sets up its lab again from the start, so work of your own in that lab can be lost.
