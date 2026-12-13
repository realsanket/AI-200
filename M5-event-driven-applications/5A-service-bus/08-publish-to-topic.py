"""Publish job-finished events to a topic.

Shows: a sender writes to the topic, not to a subscription. The labels that filters read (the subject and the
application_properties) must be on the message, because filters cannot look inside the body.
Needs: the "Azure Service Bus Data Sender" role on the namespace, and the topic from the README.
Run: python 08-publish-to-topic.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from dotenv import load_dotenv

load_dotenv()

events = [
    {"jobId": "job-101", "documentId": "doc-001", "operation": "summarize", "status": "completed"},
    {"jobId": "job-102", "documentId": "doc-002", "operation": "translate", "status": "completed"},
    {"jobId": "job-103", "documentId": "doc-003", "operation": "summarize", "status": "failed"},
    {"jobId": "job-104", "documentId": "doc-004", "operation": "translate", "status": "failed"},
]

messages = [
    ServiceBusMessage(
        json.dumps(event),
        content_type="application/json",
        message_id=event["jobId"],
        subject=f"job-{event['status']}",
        application_properties={"operation": event["operation"], "status": event["status"]},
    )
    for event in events
]

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_topic_sender(os.environ["TOPIC_NAME"]) as sender:
        sender.send_messages(messages)

for message in messages:
    print(f"Published {message.message_id}: subject={message.subject}, properties={message.application_properties}")
