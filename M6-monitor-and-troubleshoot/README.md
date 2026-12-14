# M6 · Monitor and troubleshoot Azure applications

Collect logs, trace one request across two services with OpenTelemetry, and find a failure with KQL.

![What you build in this module: two container apps send their logs and OpenTelemetry traces to a Log Analytics workspace and Application Insights, and KQL queries find the root cause of an HTTP 500](6A-observability/images/what-you-build.png)

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [6A · Azure Monitor, OpenTelemetry and KQL](6A-observability/) | diagnose a slow or failing AI backend | `rg-demo-ai200-m6-monitor` |
