import json
import logging

import azure.functions as func

app = func.FunctionApp()


@app.function_name(name="process_job")
@app.service_bus_queue_trigger(arg_name="msg", queue_name="document-jobs", connection="ServiceBusConnection")
def process_job(msg: func.ServiceBusMessage):
    """Runs once for each job that lands on the document-jobs queue."""
    job = json.loads(msg.get_body().decode("utf-8"))

    # Raising makes the runtime abandon the message: Service Bus delivers it again,
    # and dead-letters it once its maximum delivery count is reached.
    if job["operation"] != "summarize":
        raise ValueError(f"{job['jobId']}: unknown operation {job['operation']}")

    logging.info("Summarizing %s for job %s", job["documentId"], job["jobId"])
