"""The document-processing worker: receives jobs from a queue, "processes" each one, and finishes it.

It runs until the platform stops it. Every line it prints starts with the name of the replica that printed it, so the
logs show which replica handled which job. There is no model: processing is a sleep.
The queue is either a Service Bus queue (QUEUE_BACKEND=servicebus, the default) or an Azure Storage queue
(QUEUE_BACKEND=storage). The work is the same: only the way a job is received and finished differs.
Settings come from environment variables: QUEUE_NAME and, with a user-assigned managed identity, AZURE_CLIENT_ID. For
Service Bus also SERVICEBUS_FULLY_QUALIFIED_NAMESPACE, for the Storage queue also STORAGE_ACCOUNT.
PROCESSING_SECONDS is optional.
"""
import json
import os
import socket
import time

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient
from azure.storage.queue import QueueClient

# Container Apps sets CONTAINER_APP_REPLICA_NAME; the host name is the fallback when it runs elsewhere.
replica = os.environ.get("CONTAINER_APP_REPLICA_NAME", socket.gethostname())
processing_seconds = float(os.environ.get("PROCESSING_SECONDS", "10"))
backend = os.environ.get("QUEUE_BACKEND", "servicebus")
queue_name = os.environ["QUEUE_NAME"]
credential = DefaultAzureCredential()


def process(job):
    """The pretend work."""
    print(f"{replica}: processing {job['jobId']} ({job['operation']} {job['documentId']})")
    time.sleep(processing_seconds)


def run_service_bus():
    """Peek-lock: the job is locked while it is processed, and removed when it is completed."""
    with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], credential) as client:
        with client.get_queue_receiver(queue_name) as receiver:
            print(f"{replica}: waiting for jobs on the Service Bus queue {queue_name}")
            while True:
                for message in receiver.receive_messages(max_message_count=1, max_wait_time=30):
                    job = json.loads(str(message))
                    process(job)
                    receiver.complete_message(message)
                    print(f"{replica}: completed {job['jobId']}")


def run_storage_queue():
    """A received message is hidden for the visibility timeout, and removed when it is deleted."""
    queue = QueueClient(
        account_url=f"https://{os.environ['STORAGE_ACCOUNT']}.queue.core.windows.net",
        queue_name=queue_name,
        credential=credential,
    )
    print(f"{replica}: waiting for jobs on the Storage queue {queue_name}")
    while True:
        found = False
        for message in queue.receive_messages(messages_per_page=1, visibility_timeout=60):
            found = True
            job = json.loads(message.content)
            process(job)
            queue.delete_message(message)
            print(f"{replica}: completed {job['jobId']}")
        if not found:
            time.sleep(5)  # the queue is empty: look again in a moment


if backend == "storage":
    run_storage_queue()
else:
    run_service_bus()
