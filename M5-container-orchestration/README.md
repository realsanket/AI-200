# M5 · Container orchestration and scaling

Run, update and scale containers: Azure Container Apps first, then Azure Kubernetes Service.

Before this module: [M4, events and serverless](../M4-event-driven-applications/), where you meet the queues that a worker here is
scaled on. After it: [M6, monitoring and troubleshooting](../M6-monitor-and-troubleshoot/).

![SketchCart's web app runs in Azure Container Apps, scaled on HTTP requests, and in Azure Kubernetes Service, and a worker in Container Apps is scaled by KEDA on the length of a queue](images/what-you-build.png)

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [5A · Azure Container Apps](5A-container-apps/) | a versioned API: revisions, labels, traffic, scaling, session affinity and a scheduled job | `rg-demo-ai200-aca` |
| [5A · Event-driven scaling with KEDA](5A-container-apps/keda/) (part of 5A) | workers that scale on the length of a queue | `rg-demo-ai200-keda` |
| [5B · Azure Kubernetes Service](5B-aks/) | a highly available API: three pods, an internal Service, autoscaling and a rolling update by manifest | `rg-demo-ai200-aks` |

## Choosing the right container hosting service

The last lecture of the module, "Choosing between Azure App Service, Azure Container Apps and AKS" (5C), has no files and creates
nothing in Azure. By then you have run a container on all three: [Azure App Service](../M1-build-and-deploy/1C-app-service/) in M1,
and Container Apps and AKS here. Start from what the application needs:

| What the application needs | Service to consider | What you get |
|---|---|---|
| A website or a web API, from code or from a container, with no infrastructure to manage | Azure App Service | fully managed web hosting, optimized for web applications |
| Several containerized services, background jobs, or scaling on traffic and on events, down to zero | Azure Container Apps | serverless containers with revisions, traffic splitting, KEDA scale rules and jobs; no direct access to the Kubernetes API |
| The Kubernetes API itself, or any Kubernetes workload | Azure Kubernetes Service | managed Kubernetes; in AKS Standard you manage the cluster's configuration and operations, and AKS Automatic takes on more of that for you |

What you pay while nothing happens differs too. An App Service plan (Basic and up) is billed while it exists, even when the app
is stopped. A container app at zero replicas has no usage charges. An AKS cluster's nodes are billed for as long as they exist.

Two limits can rule a service out: Container Apps runs Linux images only, and rules that say which applications on one platform
may talk to each other (network policies) need AKS.

The choice is made for each part of an application, not once for all of it: a web app on App Service and a worker on Container
Apps can belong together.

None of the three is better. Pick the one that does what the application needs with the least for you to operate. The comparison
follows
[Comparing Container Apps with other Azure container options](https://learn.microsoft.com/azure/container-apps/compare-options),
which also covers Azure Container Instances and Azure Functions.
