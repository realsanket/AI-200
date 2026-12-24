"""Publish one event to the custom topic with a SAS token instead of your sign-in.

Shows: a topic can be published to with a signed token as well as with a Microsoft Entra identity. The token carries
its own expiry (the e= part). When it expires the publisher can no longer publish. That is the token's expiry, and it is
not the lifetime of an event: an event that was published lives as long as the subscription's --event-ttl says.
The token is made here from the topic's access key. Keep the key out of files and out of git: it is read from the
environment, not from .env, and only the token's expiry is printed.
Needs: EVENTGRID_TOPIC_ENDPOINT in .env, and the topic's key in the EVENTGRID_TOPIC_KEY environment variable.
Run:   EVENTGRID_TOPIC_KEY="$(az eventgrid topic key list --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME"
         --query key1 --output tsv)" python 03-publish-with-sas.py        (one command: see the README)
       Add --expired for a token that ended a minute ago: Event Grid refuses it.
"""
import datetime
import os
import sys
from urllib.parse import parse_qs

from azure.core.credentials import AzureSasCredential
from azure.eventgrid import EventGridEvent, EventGridPublisherClient, generate_sas
from dotenv import load_dotenv

load_dotenv()
endpoint = os.environ["EVENTGRID_TOPIC_ENDPOINT"]
topic_key = os.environ["EVENTGRID_TOPIC_KEY"]

# The token is r={resource}&e={expiry}&s={signature}. It is valid for five minutes.
expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=5)
if "--expired" in sys.argv:
    expires = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)
token = generate_sas(endpoint, topic_key, expires)
print(f"SAS token made. It expires at {parse_qs(token)['e'][0]}")

client = EventGridPublisherClient(endpoint, AzureSasCredential(token))
data = {"jobId": "job-101", "documentId": "doc-001", "status": "succeeded"}
event = EventGridEvent(subject="documents/doc-001", event_type="Document.Processed", data=data, data_version="1.0")
client.send(event)
print(f"Sent {event.event_type} for {event.subject} with the token (event id {event.id})")
