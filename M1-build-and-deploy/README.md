# M1 · Build and deploy containerized applications

Put a small Python web app in a container, store its image in Azure Container Registry, build it in the cloud, and run it on Azure App Service.

![The version page goes from your computer, to Azure Container Registry, to Azure App Service](images/what-you-build.png)

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [1A · Containers and Docker](1A-docker/) | the version page, on your machine | none: runs on your machine |
| [1B · Azure Container Registry and ACR Tasks](1B-container-registry/) | build, push and automate the image | `rg-demo-ai200-m1-acr` |
| [1C · Containers on Azure App Service](1C-app-service/) | the version page, hosted | `rg-demo-ai200-m1-appsvc` |
