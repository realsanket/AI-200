# M6 · Monitor and troubleshoot Azure applications

Collect logs, trace one request across two services with OpenTelemetry, and find a failure with KQL.

Before this module: [M5, container orchestration](../M5-container-orchestration/), where you first read a container app's logs.
It is the last module: the course ends with a wrap-up of the whole architecture, which has no files.

![What you build in this module: two container apps send their logs and OpenTelemetry traces to a Log Analytics workspace and Application Insights, and KQL queries find the root cause of an HTTP 500](6A-observability/images/what-you-build.png)

The module's three parts share one folder, [6A-observability/](6A-observability/), and one resource group. You can start at any of
them: its README has the lectures, the commands, `setup.sh`, `start-at.sh` and the clean-up.

| Section | Example | Resource group |
|---|---|---|
| [6A · Azure Monitor and Log Analytics](6A-observability/README.md#collect-and-inspect-container-application-logs-using-azure-monitor) | collect what two apps print | `rg-demo-ai200-monitor` |
| [6B · OpenTelemetry and Application Insights](6A-observability/README.md#instrument-python-applications-using-opentelemetry) | one request followed across both apps | the same |
| [6C · Troubleshooting with KQL](6A-observability/README.md#kql-fundamentals-where-project-summarize-and-render) | diagnose a slow or failing AI backend | the same |
