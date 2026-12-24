"""Send one document job to the queue.

Shows: a message is a body plus labels. The body is the job as JSON. The labels (message_id, correlation_id and
application_properties) ride on the outside, so they can be read without opening the body.
Needs: the "Azure Service Bus Data Sender" role on the namespace, and the queue from the README.
Run: python 01-send-job.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from dotenv import load_dotenv

load_dotenv()

job = {"jobId": "job-101", "documentId": "doc-001", "operation": "summarize"}

message = ServiceBusMessage(
    json.dumps(job),
    content_type="application/json",
    # message_id is what duplicate detection reads (the duplicate detection lab), and what a reply's correlation_id points back to
    message_id=job["jobId"],
    correlation_id=job["documentId"],
    application_properties={"operation": job["operation"]},
)

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_sender(os.environ["QUEUE_NAME"]) as sender:
        sender.send_messages(message)

print(f"Sent message {message.message_id} for {message.correlation_id}")
print(f"  body: {message}")
print(f"  application properties: {message.application_properties}")
