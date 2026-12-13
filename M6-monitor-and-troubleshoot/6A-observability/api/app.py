"""The front API: POST /process-document asks the backend to do the work.

The API waits only TIMEOUT_SECONDS for the backend. If the backend is slower, or fails, the API answers HTTP 500.

Needs: BACKEND_URL, where the backend listens. With APPLICATIONINSIGHTS_CONNECTION_STRING set, it also sends its
telemetry to Application Insights.
Run:   OTEL_SERVICE_NAME=api BACKEND_URL=http://localhost:8001 flask --app app run --port 8000
"""
import os

import requests
from azure.monitor.opentelemetry import configure_azure_monitor
from dotenv import load_dotenv

load_dotenv()

# The distro: one call turns on traces, metrics and logs, and instruments Flask and requests.
if os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    configure_azure_monitor()

from flask import Flask  # noqa: E402  (after configure_azure_monitor, which instruments Flask)

BACKEND_URL = os.environ["BACKEND_URL"]
TIMEOUT_SECONDS = 1

app = Flask(__name__)


@app.post("/process-document")
def process_document():
    print("api: sending the document to the backend")
    try:
        reply = requests.post(f"{BACKEND_URL}/process", timeout=TIMEOUT_SECONDS)
        reply.raise_for_status()
    except requests.RequestException as error:
        print(f"api: the backend call failed: {error}")
        raise  # Flask answers HTTP 500
    return reply.json()
