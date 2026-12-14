"""Publish five document events that differ in type, subject and data, to try Event Grid filters on.

Shows what each filter on an event subscription lets through (the README lists the results).
Needs: EVENTGRID_TOPIC_ENDPOINT in .env, and the EventGrid Data Sender role on the topic
for the account you signed in with (az login).
Run:   python 02-publish-for-filters.py
"""
import os

from azure.eventgrid import EventGridEvent, EventGridPublisherClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()
client = EventGridPublisherClient(os.environ["EVENTGRID_TOPIC_ENDPOINT"], DefaultAzureCredential())

# (subject, event type, data). The data carries a number (pages), a string (fileType) and a boolean (reviewed) for the
# advanced filters to test. doc-001 has exactly 10 pages: the value on the edge of "greater than 10".
EVENTS = [
    (
        "documents/doc-001",
        "Document.Processed",
        {"jobId": "job-101", "documentId": "doc-001", "pages": 10, "fileType": "pdf", "reviewed": True},
    ),
    (
        "documents/doc-002",
        "Document.Processed",
        {"jobId": "job-102", "documentId": "doc-002", "pages": 40, "fileType": "pdf", "reviewed": True},
    ),
    (
        "documents/doc-003",
        "Document.Failed",
        {"jobId": "job-103", "documentId": "doc-003", "reason": "unreadable file", "fileType": "docx"},
    ),
    (
        "archive/doc-004",
        "Document.Processed",
        {"jobId": "job-104", "documentId": "doc-004", "pages": 25, "fileType": "pdf", "reviewed": False},
    ),
    (
        "archive/doc-005",
        "Document.Failed",
        {"jobId": "job-105", "documentId": "doc-005", "reason": "file too large", "fileType": "docx"},
    ),
]

events = [EventGridEvent(subject=s, event_type=t, data=d, data_version="1.0") for s, t, d in EVENTS]
client.send(events)

for event in events:
    print(f"{event.event_type:20} {event.subject:20} {event.data}")
