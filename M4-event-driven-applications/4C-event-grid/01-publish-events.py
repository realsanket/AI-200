"""Publish one Document.Processed event to an Event Grid custom topic.

Shows how a finished document job announces itself without knowing who listens.
Needs: EVENTGRID_TOPIC_ENDPOINT in .env, and the EventGrid Data Sender role on the topic
for the account you signed in with (az login).
Run:   python 01-publish-events.py          a normal event
       python 01-publish-events.py --fail   an event marked so the handler fails on purpose
"""
import os
import sys

from azure.eventgrid import EventGridEvent, EventGridPublisherClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
client = EventGridPublisherClient(os.environ["EVENTGRID_TOPIC_ENDPOINT"], DefaultAzureCredential())

data = {"jobId": "job-101", "documentId": "doc-001", "status": "succeeded"}
if "--fail" in sys.argv:
    data["failOnPurpose"] = True

event = EventGridEvent(subject="documents/doc-001", event_type="Document.Processed", data=data, data_version="1.0")
client.send(event)
print(f"Sent {event.event_type} for {event.subject} (event id {event.id}): {data}")
