import json
import logging

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.function_name(name="submit")
@app.route(route="submit", methods=["POST"])
@app.queue_output(arg_name="outq", queue_name="doc-jobs", connection="AzureWebJobsStorage")
def submit(req: func.HttpRequest, outq: func.Out[str]) -> func.HttpResponse:
    """The HTTP trigger starts the function. The output binding writes the job to a Storage queue: no queue code here."""
    try:
        job = req.get_json()
    except ValueError:
        return func.HttpResponse("The body must be JSON.", status_code=400)

    if not isinstance(job, dict) or "documentId" not in job or "operation" not in job:
        return func.HttpResponse("Send documentId and operation.", status_code=400)

    outq.set(json.dumps(job))
    return func.HttpResponse("Accepted.", status_code=202)


@app.function_name(name="process")
@app.queue_trigger(arg_name="msg", queue_name="doc-jobs", connection="AzureWebJobsStorage")
@app.blob_input(arg_name="settings", path="config/settings.json", connection="AzureWebJobsStorage")
@app.blob_output(arg_name="result", path="results/{documentId}.json", connection="AzureWebJobsStorage")
def process(msg: func.QueueMessage, settings: str, result: func.Out[str]) -> None:
    """The queue message starts the function. The input binding brings in config/settings.json from Blob Storage, and
    the output binding writes the result to results/<documentId>.json. {documentId} in the path is read from the
    queue message's JSON."""
    job = json.loads(msg.get_body().decode("utf-8"))
    config = json.loads(settings)

    logging.info("Processing %s (%s) with settings %s", job["documentId"], job["operation"], config)
    result.set(json.dumps({"documentId": job["documentId"], "operation": job["operation"], "status": "done"}))


@app.function_name(name="tick")
@app.timer_trigger(schedule="0 */5 * * * *", arg_name="timer", run_on_startup=False)
def tick(timer: func.TimerRequest) -> None:
    """The clock starts the function: every five minutes (second, minute, hour, day, month, day of week)."""
    logging.info("The timer fired. Past due: %s", timer.past_due)
