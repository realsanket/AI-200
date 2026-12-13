"""Settle one job three ways: abandon it, defer it, then complete it.

Shows: abandon releases the lock and the job comes back, with a higher delivery count. Defer sets the job aside:
a normal receive no longer returns it, and you must ask for it by its sequence number. Dead-lettering is the next file.
Needs: the "Azure Service Bus Data Receiver" role on the namespace, and a job in the queue (run 01-send-job.py or
02-send-batch.py).
Run: python 05-settle.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient
from dotenv import load_dotenv

load_dotenv()

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_receiver(os.environ["QUEUE_NAME"]) as receiver:
        messages = receiver.receive_messages(max_message_count=1, max_wait_time=5)
        if not messages:
            raise SystemExit("The queue is empty. Run 01-send-job.py or 02-send-batch.py first.")

        message = messages[0]
        print(f"1. Received {json.loads(str(message))['jobId']}, delivery count {message.delivery_count}")
        receiver.abandon_message(message)
        print("   Abandoned: the lock is released and the job goes back to the queue.")

        message = receiver.receive_messages(max_message_count=1, max_wait_time=5)[0]
        print(f"2. Received {json.loads(str(message))['jobId']}, delivery count {message.delivery_count}")
        sequence_number = message.sequence_number  # the only way to ask for a deferred message again
        receiver.defer_message(message)
        print(f"   Deferred: set aside. Ask for it by sequence number {sequence_number}.")

        deferred = receiver.receive_deferred_messages(sequence_number)[0]
        print(f"3. Received the deferred job {json.loads(str(deferred))['jobId']} by its sequence number")
        receiver.complete_message(deferred)
        print("   Completed: the job is removed from the queue.")
