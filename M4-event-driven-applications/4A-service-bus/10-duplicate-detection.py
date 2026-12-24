"""Send the same job twice to a queue that has duplicate detection on, and count what arrives.

Shows: duplicate detection reads the message_id. A second send with an id the queue has already seen inside its window
is accepted (the send call succeeds) and then dropped, so one message arrives. Two different ids arrive as two messages.
The window is the queue's setting, 10 minutes by default. It catches a producer that sends the same message again; it
does not catch a message that is delivered twice to a consumer after a lost lock, so a worker must still be idempotent.
Needs: the "Azure Service Bus Data Sender" and "Azure Service Bus Data Receiver" roles on the namespace, and the
document-jobs-dedup queue from the README (DEDUP_QUEUE_NAME in .env).
Run: python 10-duplicate-detection.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from dotenv import load_dotenv

load_dotenv()

QUEUE = os.environ["DEDUP_QUEUE_NAME"]


def job_message(job_id, document_id):
    job = {"jobId": job_id, "documentId": document_id, "operation": "summarize"}
    return ServiceBusMessage(json.dumps(job), content_type="application/json", message_id=job_id)


def drain(client):
    """Receive and complete everything in the queue; return the message ids that arrived."""
    arrived = []
    with client.get_queue_receiver(QUEUE, max_wait_time=5) as receiver:
        for message in receiver:  # stops after 5 seconds with no new message
            arrived.append(message.message_id)
            receiver.complete_message(message)
    return arrived


with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_sender(QUEUE) as sender:
        print("Sending job-201 twice, with the same message_id...")
        sender.send_messages(job_message("job-201", "doc-201"))
        sender.send_messages(job_message("job-201", "doc-201"))
    arrived = drain(client)
    print(f"  {len(arrived)} message(s) arrived: {arrived}")

    with client.get_queue_sender(QUEUE) as sender:
        print("Sending job-202 and job-203, two different message_ids...")
        sender.send_messages(job_message("job-202", "doc-202"))
        sender.send_messages(job_message("job-203", "doc-203"))
    arrived = drain(client)
    print(f"  {len(arrived)} message(s) arrived: {arrived}")
    if not arrived:
        print("Nothing arrived: these ids were already sent in the last 10 minutes, so every send was dropped.")
        print("Wait for the window to pass, or change the ids, and run it again.")
