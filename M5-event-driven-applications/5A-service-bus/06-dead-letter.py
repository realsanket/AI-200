"""Process the queue with one receive loop that settles each job the right way for what happened to it.

Shows: three outcomes, three settlements. Done: complete. A transient error, one that a retry can fix: abandon, and the
job comes back. A job that can never succeed (the body is not valid JSON, or the operation is not one this worker knows):
dead-letter it with a reason and a description, so a person can see why it was set aside.
Needs: the "Azure Service Bus Data Receiver" role on the namespace, and jobs in the queue (run 02-send-batch.py with
--malformed).
Run: python 06-dead-letter.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient
from dotenv import load_dotenv

load_dotenv()

SUPPORTED_OPERATIONS = {"summarize"}
FAILS_ONCE = "job-104"  # the summarization service fails once for this job, then recovers


class InvalidJob(Exception):
    """The JSON does not contain the fields needed to identify and process the job."""


class UnsupportedOperation(Exception):
    """The worker does not know the operation. A retry will never fix that."""


class TransientServiceError(Exception):
    """The summarization service failed for a moment. A retry can fix that."""


failed_once = set()


def process(job):
    """The pretend work: raises for the two kinds of failure."""
    if not isinstance(job, dict) or any(
        not isinstance(job.get(field), str) or not job[field].strip()
        for field in ("jobId", "documentId", "operation")
    ):
        raise InvalidJob()
    if job["operation"] not in SUPPORTED_OPERATIONS:
        raise UnsupportedOperation(job["operation"])
    if job["jobId"] == FAILS_ONCE and job["jobId"] not in failed_once:
        failed_once.add(job["jobId"])
        raise TransientServiceError()


# Python uses an explicit receiver and loop. In .NET a processor is configured with handlers before StartProcessingAsync.
# Step 1: create the client.
with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    # Step 2: create the receiver for the queue. Peek-lock is the default: a message stays in the queue until it is settled.
    with client.get_queue_receiver(os.environ["QUEUE_NAME"], max_wait_time=5) as receiver:
        # The loop stops after 5 seconds with no new message.
        for message in receiver:
            # The try/except below implements message processing and expected failure settlement.
            try:
                job = json.loads(str(message))
                process(job)
                receiver.complete_message(message)
                print(f"{job['jobId']}: completed (delivery count {message.delivery_count})")
            except json.JSONDecodeError:
                receiver.dead_letter_message(
                    message,
                    reason="MalformedPayload",
                    error_description="The message body is not valid JSON.",
                )
                print(f"{message.message_id}: dead-lettered (the body is not valid JSON)")
            except InvalidJob:
                receiver.dead_letter_message(
                    message,
                    reason="MalformedPayload",
                    error_description="Expected nonempty jobId, documentId and operation strings.",
                )
                print(f"{message.message_id}: dead-lettered (missing or invalid job fields)")
            except UnsupportedOperation as error:
                receiver.dead_letter_message(
                    message,
                    reason="UnsupportedOperation",
                    error_description=f"The worker does not know the operation '{error}'.",
                )
                print(f"{job['jobId']}: dead-lettered ({error} is not supported)")
            except TransientServiceError:
                receiver.abandon_message(message)
                print(f"{job['jobId']}: the summarization service failed, abandoned: it comes back")
