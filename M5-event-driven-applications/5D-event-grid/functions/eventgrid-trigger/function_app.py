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
    if data.get("failOnPurpose"):
        raise RuntimeError(f"Failing on purpose for event {event.id}")
