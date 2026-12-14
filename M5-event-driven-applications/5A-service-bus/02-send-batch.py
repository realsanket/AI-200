"""Send several document jobs in one batch.

Shows: a batch is sent in one call. The last job has a misspelled operation, the way a buggy producer might send it;
the dead-letter lecture deals with it. With --malformed the batch also holds job-106, whose body is cut off and is not
valid JSON: the dead-letter lecture sets that one aside too, with a different reason.
Needs: the "Azure Service Bus Data Sender" role on the namespace, and the queue from the README.
Run: python 02-send-batch.py [--malformed]
"""
import json
import os
import sys

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from dotenv import load_dotenv

load_dotenv()

malformed = "--malformed" in sys.argv[1:]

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
        if malformed:
            # A body that stops in the middle, the way a producer that crashed while writing might leave it.
            batch.add_message(
                ServiceBusMessage(
                    '{"jobId": "job-106", "operation": ',
                    content_type="application/json",
                    message_id="job-106",
                    correlation_id="doc-006",
                )
            )
        sender.send_messages(batch)

sent = [job["jobId"] for job in jobs] + (["job-106"] if malformed else [])
print(f"Sent {len(batch)} jobs in one batch: {', '.join(sent)}")
