"""Send several document jobs in one batch.

Shows: a batch is sent in one call. The last job has a misspelled operation, the way a buggy producer might send it;
the dead-letter lecture deals with it.
Needs: the "Azure Service Bus Data Sender" role on the namespace, and the queue from the README.
Run: python 02-send-batch.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from dotenv import load_dotenv

load_dotenv()

jobs = [
    {"jobId": "job-102", "documentId": "doc-002", "operation": "summarize"},
    {"jobId": "job-103", "documentId": "doc-003", "operation": "summarize"},
    {"jobId": "job-104", "documentId": "doc-004", "operation": "summarize"},
    {"jobId": "job-105", "documentId": "doc-005", "operation": "summarise"},
]

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_sender(os.environ["QUEUE_NAME"]) as sender:
        batch = sender.create_message_batch()
        for job in jobs:
            batch.add_message(
                ServiceBusMessage(
                    json.dumps(job),
                    content_type="application/json",
                    message_id=job["jobId"],
                    correlation_id=job["documentId"],
                    application_properties={"operation": job["operation"]},
                )
            )
        sender.send_messages(batch)

print(f"Sent {len(batch)} jobs in one batch: {', '.join(job['jobId'] for job in jobs)}")
