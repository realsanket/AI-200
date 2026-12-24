# M4 · Event-driven and serverless AI applications

One small story runs through the module. Suppliers of our made-up online shop SketchCart upload product manuals, and the shop wants a short summary of each: the backend accepts the job, processes it in the background, and announces when it is done. No real summarization model is needed: the services are the point. Each section still has its own resources.

Before this module: [M3, the data services](../M3-data-for-ai/), where you read the Cosmos DB change feed yourself. In 4B a function
does it for you. After it: [M5, container orchestration](../M5-container-orchestration/), where KEDA scales a worker on the length
of a queue.

![A function accepts a document job and puts it on a Service Bus queue, a second function processes it, and an Event Grid event announces that it is done](images/what-you-build.png)

Every section stands on its own: start at any of them. Each one's README has its lectures, its commands and its clean-up.

| Section | Example | Resource group |
|---|---|---|
| [4A · Azure Service Bus](4A-service-bus/) | a queue of document jobs | `rg-demo-ai200-servicebus` |
| [4B · Azure Functions](4B-functions/) | a serverless document-processing API, and a function on the Cosmos DB change feed | `rg-demo-ai200-functions` |
| [4C · Azure Event Grid](4C-event-grid/) | an event when a document is processed | `rg-demo-ai200-eventgrid` |
