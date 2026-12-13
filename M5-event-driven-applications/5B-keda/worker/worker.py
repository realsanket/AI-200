"""The document-processing worker: receives jobs from the queue, "processes" each one, and completes it.

It runs until the platform stops it. Every line it prints starts with the name of the replica that printed it, so the
logs show which replica handled which job. There is no model: processing is a sleep.
Settings come from environment variables: SERVICEBUS_FULLY_QUALIFIED_NAMESPACE, QUEUE_NAME and, with a user-assigned
managed identity, AZURE_CLIENT_ID. PROCESSING_SECONDS is optional.
"""
import json
import os
import socket
import time

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient

# Container Apps sets CONTAINER_APP_REPLICA_NAME; the host name is the fallback when it runs elsewhere.
replica = os.environ.get("CONTAINER_APP_REPLICA_NAME", socket.gethostname())
processing_seconds = float(os.environ.get("PROCESSING_SECONDS", "10"))

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_receiver(os.environ["QUEUE_NAME"]) as receiver:
        print(f"{replica}: waiting for jobs")
        while True:
            for message in receiver.receive_messages(max_message_count=1, max_wait_time=30):
                job = json.loads(str(message))
                print(f"{replica}: processing {job['jobId']} ({job['operation']} {job['documentId']})")
                time.sleep(processing_seconds)  # the pretend work
                receiver.complete_message(message)
                print(f"{replica}: completed {job['jobId']}")
