import json
import logging
import os
import uuid

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.function_name(name="submit_job")
@app.route(route="jobs", methods=["POST"])
def submit_job(req: func.HttpRequest) -> func.HttpResponse:
    """Accept a document job and answer 202 with its job id."""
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
    logging.info("Accepted %s", job)
    return func.HttpResponse(json.dumps(job), status_code=202, mimetype="application/json")


@app.function_name(name="config_check")
@app.route(route="config-check", methods=["GET"])
def config_check(req: func.HttpRequest) -> func.HttpResponse:
    """Say whether SUMMARIZER_API_KEY arrived. An unresolved Key Vault reference
    arrives as the reference text itself, so check for that. Never return the value."""
    value = os.environ.get("SUMMARIZER_API_KEY", "")
    arrived = bool(value) and not value.startswith("@Microsoft.KeyVault")
    return func.HttpResponse(json.dumps({"SUMMARIZER_API_KEY": "arrived" if arrived else "missing"}),
                             mimetype="application/json")
