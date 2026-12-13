"""Read the dead-letter queue, fix each job, send it back to the queue, and complete the dead-lettered copy.

Shows: the dead-letter queue is a sub-queue of the queue, read with the same receiver. There is no "move back":
replaying means sending a new message and then completing the dead-lettered one.
Needs: the Data Sender and Data Receiver roles on the namespace, and a dead-lettered job (run 06-dead-letter.py).
Run: python 07-replay-dead-letters.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage, ServiceBusSubQueue
from dotenv import load_dotenv

load_dotenv()

replayed = 0

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_sender(os.environ["QUEUE_NAME"]) as sender:
        with client.get_queue_receiver(
            os.environ["QUEUE_NAME"], sub_queue=ServiceBusSubQueue.DEAD_LETTER, max_wait_time=5
        ) as receiver:
            for message in receiver:  # stops after 5 seconds with no new message
                print(f"Dead-lettered: {message.dead_letter_reason}: {message.dead_letter_error_description}")

                job = json.loads(str(message))
                job["operation"] = "summarize"  # the fix: the producer had misspelled the operation

                sender.send_messages(
                    ServiceBusMessage(
                        json.dumps(job),
                        content_type="application/json",
                        message_id=job["jobId"],
                        correlation_id=job["documentId"],
                        application_properties={"operation": job["operation"]},
                    )
                )
                receiver.complete_message(message)  # removes the dead-lettered copy
                replayed += 1
                print(f"Replayed {job['jobId']} to the queue and completed its dead-lettered copy.")

print(f"Replayed {replayed} job(s).")
