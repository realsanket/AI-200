"""Process the queue and dead-letter every job this worker cannot handle.

Shows: a job that can never succeed (here, an operation the worker does not know) should not be retried. Dead-letter
it with a reason and a description, so a person can see why it was set aside.
Needs: the "Azure Service Bus Data Receiver" role on the namespace, and jobs in the queue (run 02-send-batch.py).
Run: python 06-dead-letter.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient
from dotenv import load_dotenv

load_dotenv()

SUPPORTED_OPERATIONS = {"summarize"}

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_receiver(os.environ["QUEUE_NAME"], max_wait_time=5) as receiver:
        for message in receiver:  # stops after 5 seconds with no new message
            job = json.loads(str(message))
            if job["operation"] in SUPPORTED_OPERATIONS:
                receiver.complete_message(message)
                print(f"{job['jobId']}: completed")
            else:
                receiver.dead_letter_message(
                    message,
                    reason="UnsupportedOperation",
                    error_description=f"The worker does not know the operation '{job['operation']}'.",
                )
                print(f"{job['jobId']}: dead-lettered ({job['operation']} is not supported)")
