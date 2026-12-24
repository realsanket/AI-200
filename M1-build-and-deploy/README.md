# M1 · Build and deploy containerized applications

Put the small Python web app of **SketchCart**, our made-up online shop, in a container, store its image in Azure Container Registry, run it on Azure App Service, and then let Azure build it on every change. The app and its image are called `sketchcart-web` in every section.

![SketchCart's web app goes from your computer to Azure Container Registry and Azure App Service, then a commit on GitHub makes ACR Tasks build a new image that you deploy to the same web app](images/what-you-build.png)

Azure Container Registry, App Service and ACR Tasks are one story: one resource group, `rg-demo-ai200-m1-acr`, with one registry, one managed identity (`id-sketchcart-app`) and one web app. What you make in one section is used in the next. You can still start at any of them: each section's `setup.sh` takes what you already have and makes only what is missing. Each one's README has its lectures, its commands, and what to do when you stop for today.

| Section | Example | Resource group |
|---|---|---|
| [1A · Docker foundations](1A-docker/) (skip it if you know Docker) | SketchCart's web app, on your machine | none: runs on your machine |
| [1B · Azure Container Registry](1B-container-registry/) | store the image, and give the app the right to pull it | `rg-demo-ai200-m1-acr` |
| [1C · Containers on Azure App Service](1C-app-service/) | SketchCart's web app, hosted | the same |
| [1D · ACR Tasks and automated image builds](1D-acr-tasks/) | Azure builds the image, and you deploy a build | the same |

**Cost:** the registry is billed per day and the web app's plan for every hour it exists. When you finish, delete the resource group.
