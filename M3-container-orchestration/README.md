# M3 · Container orchestration and scaling

Run, update and scale containers: Azure Container Apps first, then Azure Kubernetes Service.

![The version page is pulled from a registry into Azure Container Apps in one resource group, and into Azure Kubernetes Service in the other](images/what-you-build.png)

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [3A · Azure Container Apps](3A-container-apps/) | a versioned API: revisions, labels, traffic, scaling, session affinity and a scheduled job | `rg-demo-ai200-m3-aca` |
| [3B · Azure Kubernetes Service](3B-aks/) | a highly available API: three pods, an internal Service, autoscaling and a rolling update by manifest | `rg-demo-ai200-m3-aks` |
