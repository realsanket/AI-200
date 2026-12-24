import json
import logging

import azure.functions as func

app = func.FunctionApp()


@app.function_name(name="process_document_event")
@app.event_grid_trigger(arg_name="event")
def process_document_event(event: func.EventGridEvent):
    """Runs once for each event Event Grid delivers to this function."""
    data = event.get_json()
    logging.info("%s | %s | %s | %s", event.event_type, event.subject, event.id, data)

    # An exception is a failed delivery: Event Grid tries again, then gives up.
    # .get(): a blob event has no failOnPurpose field, and its data is not a document job.
    if data.get("failOnPurpose"):
        raise RuntimeError(f"Failing on purpose for event {event.id}")


@app.function_name(name="webhook")
@app.route(route="webhook", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def webhook(req: func.HttpRequest) -> func.HttpResponse:
    """The same handler as a plain web endpoint, to show what the Event Grid trigger does for you.

    Event Grid posts an array of events. When a subscription is created it first posts a validation event, and the
    endpoint must answer 200 with the validation code to prove it is the endpoint that was meant. An answer of 400 for a
    real event tells Event Grid the event can never be delivered: it is not retried.
    """
    for event in req.get_json():
        if event["eventType"] == "Microsoft.EventGrid.SubscriptionValidationEvent":
            code = event["data"]["validationCode"]
            return func.HttpResponse(json.dumps({"validationResponse": code}), mimetype="application/json")

        data = event.get("data") or {}
        logging.info("webhook got %s | %s | %s | %s", event["eventType"], event["subject"], event["id"], data)
        if data.get("failOnPurpose"):
            return func.HttpResponse("The event is rejected on purpose.", status_code=400)

    return func.HttpResponse(status_code=200)
