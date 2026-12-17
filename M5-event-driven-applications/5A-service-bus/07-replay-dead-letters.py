"""Read the dead-letter queue, replay the jobs a fix can save, and leave the others where they are.

Shows: the dead-letter queue is a sub-queue of the queue, read with the same receiver. There is no "move back":
replaying means sending a new message and then completing the dead-lettered one. Only a job dead-lettered for a known,
fixable reason is replayed (the misspelled operation). A job with a broken body is left for a person to look at.
Needs: the Data Sender and Data Receiver roles on the namespace, and dead-lettered jobs (run 06-dead-letter.py).
Run: python 07-replay-dead-letters.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage, ServiceBusSubQueue
from dotenv import load_dotenv

load_dotenv()

replayed = 0
left = 0

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_sender(os.environ["QUEUE_NAME"]) as sender:
        with client.get_queue_receiver(
            os.environ["QUEUE_NAME"], sub_queue=ServiceBusSubQueue.DEAD_LETTER, max_wait_time=5
        ) as receiver:
            # One batch, not a loop: a message that is abandoned goes straight back to the dead-letter queue, and a loop
            # would receive it again.
            for message in receiver.receive_messages(max_message_count=20, max_wait_time=5):
                print(f"Dead-lettered: {message.dead_letter_reason}: {message.dead_letter_error_description}")

                if message.dead_letter_reason != "UnsupportedOperation":
                    # A retry cannot fix a broken body. Put the message back where it was and leave it for a person.
                    receiver.abandon_message(message)
                    left += 1
                    print(f"Left in the dead-letter queue: {message.dead_letter_reason} ({message.message_id})")
                    continue

                try:
                    job = json.loads(str(message))
                except json.JSONDecodeError:
                    job = None

                # Only this lab's known typo is safe to correct automatically.
                if (
                    not isinstance(job, dict)
                    or job.get("operation") != "summarise"
                    or any(
                        not isinstance(job.get(field), str) or not job[field].strip()
                        for field in ("jobId", "documentId")
                    )
                ):
                    receiver.abandon_message(message)
                    left += 1
                    print(f"Left in the dead-letter queue: unknown correction ({message.message_id})")
                    continue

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

print(f"Replayed {replayed} job(s), left {left} in the dead-letter queue.")
