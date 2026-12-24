"""Receive one job in peek-lock mode, process it, and complete it.

Shows: peek-lock is the default receive mode. The message is locked for this receiver, not removed. It is removed
when you complete it. If you never complete it, the lock runs out and the job comes back.
Needs: the "Azure Service Bus Data Receiver" role on the namespace, and a job in the queue (run 01-send-job.py or
02-send-batch.py).
Run: python 03-receive-peek-lock.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusReceiveMode
from dotenv import load_dotenv

load_dotenv()

# The order in Python: a client, a receiver for the queue, then a loop that receives and settles.
# In .NET the same job is four steps: create the client, create a processor for the queue (CreateProcessor), register
# the message handler and the error handler (ProcessMessageAsync, ProcessErrorAsync), then start processing
# (StartProcessingAsync). JavaScript has no processor: receiver.subscribe takes processMessage and processError and
# starts receiving. A client on its own never consumes a message.
# The old SubscriptionClient package is the legacy way to do this; new code uses the client and the processor.
with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_receiver(os.environ["QUEUE_NAME"], receive_mode=ServiceBusReceiveMode.PEEK_LOCK) as receiver:
        messages = receiver.receive_messages(max_message_count=1, max_wait_time=5)
        if not messages:
            raise SystemExit("The queue is empty. Run 01-send-job.py or 02-send-batch.py first.")

        message = messages[0]
        job = json.loads(str(message))
        print(f"Received {job['jobId']} ({job['operation']} {job['documentId']})")
        print(f"  delivery count: {message.delivery_count}")
        print(f"  locked until:   {message.locked_until_utc}")

        print("Processing the document...")
        receiver.complete_message(message)
        print("Completed: the job is removed from the queue.")
