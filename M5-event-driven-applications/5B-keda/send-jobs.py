"""Fill the queue with document jobs, so the workers have something to scale on.

Shows: jobs pile up in the queue while no worker is running, and that pile is what the scale rule reads.
Needs: the "Azure Service Bus Data Sender" role on the namespace (setup.sh gives it to you), and the .env that setup.sh wrote.
Run: python send-jobs.py [count]    (35 jobs by default)
"""
import json
import os
import sys

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from dotenv import load_dotenv

load_dotenv()

count = int(sys.argv[1]) if len(sys.argv) > 1 else 35

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_sender(os.environ["QUEUE_NAME"]) as sender:
        batch = sender.create_message_batch()
        for n in range(1, count + 1):
            job = {"jobId": f"job-{100 + n}", "documentId": f"doc-{n:03d}", "operation": "summarize"}
            message = ServiceBusMessage(
                json.dumps(job),
                content_type="application/json",
                message_id=job["jobId"],
                correlation_id=job["documentId"],
                application_properties={"operation": job["operation"]},
            )
            try:
                batch.add_message(message)
            except ValueError:  # the batch is full: send it and start another
                sender.send_messages(batch)
                batch = sender.create_message_batch()
                batch.add_message(message)
        sender.send_messages(batch)

print(f"Sent {count} jobs to the queue {os.environ['QUEUE_NAME']}.")
