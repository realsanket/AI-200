"""The backend: pretends to process a document, and can be told to be slow or to fail.

BACKEND_MODE decides what happens, so a demo repeats exactly:
  ok    answers at once (the default)
  slow  waits SLOW_SECONDS, longer than the API is willing to wait
  fail  raises an error

Needs: nothing. With APPLICATIONINSIGHTS_CONNECTION_STRING set, it also sends its telemetry to Application Insights.
Run:   OTEL_SERVICE_NAME=backend BACKEND_MODE=slow flask --app app run --port 8001
"""
import os
import time

from azure.monitor.opentelemetry import configure_azure_monitor
from dotenv import load_dotenv

load_dotenv()

# The distro: one call turns on traces, metrics and logs, and instruments Flask and requests.
if os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    configure_azure_monitor()

from flask import Flask  # noqa: E402  (after configure_azure_monitor, which instruments Flask)

MODE = os.environ.get("BACKEND_MODE", "ok")
SLOW_SECONDS = 3

app = Flask(__name__)


@app.post("/process")
def process():
    print(f"backend: processing a document, mode={MODE}")
    if MODE == "slow":
        time.sleep(SLOW_SECONDS)
    elif MODE == "fail":
        raise RuntimeError("the document store is unavailable")
    return {"status": "processed"}
