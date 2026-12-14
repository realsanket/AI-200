# M5 · Event-driven and serverless AI applications

One small story runs through the module: a user submits a document for summarization, the backend accepts the job, processes it in the background, and announces when it is done. No real summarization model is needed: the services are the point. Each section still has its own resources.

![A document job goes from an Azure Function to a Service Bus queue to a worker scaled by KEDA, and an Event Grid event announces that it is done](images/what-you-build.png)

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [5A · Azure Service Bus](5A-service-bus/) | a queue of document jobs | `rg-demo-ai200-m5-servicebus` |
| [5B · Event-driven scaling with KEDA](5B-keda/) | workers that scale on the queue's length | `rg-demo-ai200-m5-keda` |
| [5C · Azure Functions](5C-functions/) | a serverless document-processing API | `rg-demo-ai200-m5-functions` |
| [5D · Azure Event Grid](5D-event-grid/) | an event when a document is processed | `rg-demo-ai200-m5-eventgrid` |
