"""Read the events that reached one subscription.

Shows: each subscription holds its own copy of the events its rule selected. Read two subscriptions and compare.
Needs: the "Azure Service Bus Data Receiver" role on the namespace, and the subscriptions from the README.
Run: python 09-receive-from-subscription.py <subscription>
"""
import json
import os
import sys

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient
from dotenv import load_dotenv

load_dotenv()

if len(sys.argv) != 2:
    raise SystemExit("Usage: python 09-receive-from-subscription.py <subscription>")
subscription = sys.argv[1]

received = 0

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_subscription_receiver(
        os.environ["TOPIC_NAME"], subscription, max_wait_time=5
    ) as receiver:
        for message in receiver:  # stops after 5 seconds with no new message
            event = json.loads(str(message))
            print(f"{subscription}: {event['jobId']} {event['operation']} {event['status']} (subject {message.subject})")
            receiver.complete_message(message)
            received += 1

print(f"{subscription} held {received} event(s).")
