# M2 · Secure and configure Azure applications

Keep secrets out of code with Azure Key Vault, and change how an application behaves without redeploying it with Azure App Configuration.

![The web app reads the secret from Azure Key Vault and its settings and flags from Azure App Configuration, which only points to the secret](images/what-you-build.png)

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [2A · Azure Key Vault](2A-key-vault/) | secure AI API credentials: references, SDK reads, versions and rotation | `rg-demo-ai200-m2-keyvault` |
| [2B · Azure App Configuration](2B-app-configuration/) | settings, labels, a Key Vault reference and feature flags, read by a managed identity | `rg-demo-ai200-m2-appconfig` |
