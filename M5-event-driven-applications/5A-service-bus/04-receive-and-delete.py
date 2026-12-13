"""Receive one job in receive-and-delete mode.

Shows: in this mode the message is removed as soon as it is received. There is no lock and nothing to complete,
so a crash after the receive loses the job.
Needs: the "Azure Service Bus Data Receiver" role on the namespace, and a job in the queue (run 01-send-job.py or
02-send-batch.py).
Run: python 04-receive-and-delete.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusReceiveMode
from dotenv import load_dotenv

load_dotenv()

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_receiver(
        os.environ["QUEUE_NAME"], receive_mode=ServiceBusReceiveMode.RECEIVE_AND_DELETE
    ) as receiver:
        messages = receiver.receive_messages(max_message_count=1, max_wait_time=5)
        if not messages:
            raise SystemExit("The queue is empty. Run 01-send-job.py or 02-send-batch.py first.")

        job = json.loads(str(messages[0]))
        print(f"Received {job['jobId']} ({job['operation']} {job['documentId']})")
        print("The job is already gone from the queue. If this program crashed now, nothing could bring it back.")
