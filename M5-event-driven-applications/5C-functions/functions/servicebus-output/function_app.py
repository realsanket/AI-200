import json
import logging
import uuid

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.function_name(name="queue_job")
@app.route(route="jobs", methods=["POST"])
@app.service_bus_queue_output(arg_name="msg", queue_name="document-jobs", connection="ServiceBusConnection")
def queue_job(req: func.HttpRequest, msg: func.Out[str]) -> func.HttpResponse:
    """Accept a document job, put it on the queue, answer 202."""
    try:
        body = req.get_json()
    except ValueError:
        return func.HttpResponse("The body must be JSON.", status_code=400)

    if not isinstance(body, dict) or "documentId" not in body or "operation" not in body:
        return func.HttpResponse("Send documentId and operation.", status_code=400)

    job = {
        "jobId": f"job-{uuid.uuid4().hex[:6]}",
        "documentId": body["documentId"],
        "operation": body["operation"],
    }
    msg.set(json.dumps(job))
    logging.info("Queued %s", job)
    return func.HttpResponse(json.dumps(job), status_code=202, mimetype="application/json")
