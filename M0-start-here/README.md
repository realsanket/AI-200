# M0 · Start here

What you need before the first lab, how the sections of this repository work, and how to keep your Azure costs low.

![AI-200 in one picture: six modules, from containers and Azure App Service to secrets, data services, events and monitoring, each with the sections it builds](images/ai-200-in-one-picture.png)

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
  `az acr run`) are paused on Azure free credits. Those labs in 1B need a pay-as-you-go subscription, and a `setup.sh` that
  builds an image falls back to Docker on your machine (so have Docker running).
- **The [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli)** (`az`), signed in with `az login`.
- **A Bash shell.** macOS and Linux have one; on Windows, use WSL or Azure Cloud Shell.

Each tool below is set up in the section that first needs it:

| Tool | First needed in |
|---|---|
| Python 3.13, VS Code and Docker | [1A Containers and Docker](../M1-build-and-deploy/1A-docker/) |
| Git and a GitHub account | [1B Azure Container Registry and ACR Tasks](../M1-build-and-deploy/1B-container-registry/) |
| `kubectl` (`az aks install-cli` installs it) | [3B Azure Kubernetes Service](../M3-container-orchestration/3B-aks/) |
| Azure Functions Core Tools | [5C Azure Functions](../M5-event-driven-applications/5C-functions/) |

Before a lab, check which subscription the CLI uses:

```bash
az account show --query name --output tsv
az account set --subscription "<your subscription name>"   # only if it is not the one you want
```

## How a section works

Every section is independent. You can start at any of them, and you never need resources from an earlier section.

1. **Read its README.** It says what the section starts from, which file each lecture uses, and the commands to type.
2. **Run its `setup.sh`, if it has one.** It makes the starting state in the section's own resource group (for example, a
   registry that already holds an image), and writes the names the scripts need into `.env`. It never makes the thing the
   section teaches.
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

- **Each section's resources live in one resource group.** Deleting the group deletes everything in it, and it cannot be undone:

  ```bash
  az group delete --name <the-section-resource-group> --yes --no-wait
  ```

- **Delete, don't just stop.** Some resources cost money while they exist, even when nothing uses them: an AKS cluster's nodes,
  an App Service plan, a database server.
- **A budget alert warns you; it does not stop anything.** Cost Management sends the alert when your cost passes a threshold, and
  your resources keep running. Set one up as a warning, and still delete each group when you are done.
- **Azure Cloud Shell keeps a storage account** for its files, in a group of its own. It is small, but it is not in any section's
  group.
