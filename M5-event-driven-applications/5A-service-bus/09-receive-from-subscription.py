"""Read the events that reached one subscription.

Shows: each subscription holds its own copy of the events its rule selected. Read two subscriptions and compare. The
script also prints each copy's application properties: a rule action, like the one on the completed subscription, changes
them on that subscription's copy only.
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


def readable(properties):
    """A received message returns its application property names and text values as bytes: turn them back into text."""
    return {
        (key.decode() if isinstance(key, bytes) else key): (value.decode() if isinstance(value, bytes) else value)
        for key, value in (properties or {}).items()
    }


received = 0

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_subscription_receiver(
        os.environ["TOPIC_NAME"], subscription, max_wait_time=5
    ) as receiver:
        for message in receiver:  # stops after 5 seconds with no new message
            event = json.loads(str(message))
            print(f"{subscription}: {event['jobId']} {event['operation']} {event['status']} (subject {message.subject})")
            print(f"  application properties: {readable(message.application_properties)}")
            receiver.complete_message(message)
            received += 1

print(f"{subscription} held {received} event(s).")
