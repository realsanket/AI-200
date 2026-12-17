"""The OpenTelemetry pipeline, built by hand: the parts that configure_azure_monitor() sets up for you.

It makes one span, calls the api, and (by default) sends the trace context in the traceparent header, so the api's spans and the
backend's join the same trace.

Needs: APPLICATIONINSIGHTS_CONNECTION_STRING (from .env) and the api running at API_URL.
Run:   OTEL_SERVICE_NAME=client python pipeline.py
Switches (all optional):
  API_URL=...           where the api listens (default: http://localhost:8000/process-document)
  APP_ENV=production    keep about one trace in ten that starts here (default: test, keep every trace)
  PROPAGATE=inject      send the traceparent header by hand (default)
  PROPAGATE=instrument  let the requests instrumentation send it
  PROPAGATE=none        send nothing: the api starts a trace of its own
"""
import os

import requests
from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter
from dotenv import load_dotenv
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON, ParentBased, TraceIdRatioBased
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

load_dotenv()

API_URL = os.environ.get("API_URL", "http://localhost:8000/process-document")
PROPAGATE = os.environ.get("PROPAGATE", "inject")
if PROPAGATE not in ("inject", "instrument", "none"):
    raise SystemExit("PROPAGATE must be inject, instrument or none")

# Sampling: follow the caller's decision when there is one (ParentBased). For a trace that starts here, keep every trace while
# testing (ALWAYS_ON is the SDK's always-on sampler) and about one in ten in production (a statistical target, not an exact count).
root_sampler = TraceIdRatioBased(0.1) if os.environ.get("APP_ENV") == "production" else ALWAYS_ON

# 1. The tracer provider, registered as the global one before any span exists. OTEL_SERVICE_NAME names this service.
provider = TracerProvider(sampler=ParentBased(root=root_sampler))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)

# 2. The exporter: the part that sends spans to Azure Monitor.
exporter = AzureMonitorTraceExporter(connection_string=os.environ["APPLICATIONINSIGHTS_CONNECTION_STRING"])

# 3. The span processor connects the exporter to the provider. BatchSpanProcessor queues ended spans and sends them in batches
# in the background; SimpleSpanProcessor (same module) would send each span the moment it ends.
# trace.get_tracer_provider().add_span_processor(span_processor) does the same: step 1 made this provider the global one.
span_processor = BatchSpanProcessor(exporter)
provider.add_span_processor(span_processor)

if PROPAGATE == "instrument":
    # The other way to carry the context: instrument the HTTP client. This adds the traceparent header to every requests call.
    from opentelemetry.instrumentation.requests import RequestsInstrumentor

    RequestsInstrumentor().instrument()


def call_api():
    headers = {}
    if PROPAGATE == "inject":
        # A span does not leave this process by itself. Put the current context into the outgoing headers.
        TraceContextTextMapPropagator().inject(headers)
        print(f"sending traceparent: {headers.get('traceparent')}")
    return requests.post(API_URL, headers=headers, timeout=5)


# 4. Spans: tracer.start_as_current_span makes the span and keeps it current while the block runs.
try:
    with tracer.start_as_current_span("process_request") as span:
        # Print the local ID in every propagation mode, even when no header is sent.
        print(f"client trace ID: {span.get_span_context().trace_id:032x}")
        reply = call_api()
        print(f"the api answered {reply.status_code}")
        # A manual span does not infer failure from an HTTP status code.
        if reply.status_code >= 400:
            span.set_status(trace.Status(trace.StatusCode.ERROR, f"HTTP {reply.status_code}"))
finally:
    # Let queued spans finish exporting even if the request raised an exception.
    # A successful flush does not prove that the workspace has ingested the data.
    if not provider.force_flush():
        print("Warning: the trace flush did not finish in time.")
    provider.shutdown()
