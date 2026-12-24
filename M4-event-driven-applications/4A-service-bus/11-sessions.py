"""Send the pages of two documents interleaved to a session queue, and receive each document's pages in order.

Shows: sessions give first-in, first-out processing for each session id. The sender tags every message with a session_id;
a receiver accepts one session at a time, holds a lock on it, and gets that session's messages in the order they were
sent, even though the two documents' pages were mixed together in the queue. A queue with sessions on refuses a message
that has no session_id. Sessions do not remove duplicates: that is duplicate detection, the previous file.
Needs: the "Azure Service Bus Data Sender" and "Azure Service Bus Data Receiver" roles on the namespace, and the
document-sessions queue from the README (SESSION_QUEUE_NAME in .env).
Run: python 11-sessions.py
"""
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import NEXT_AVAILABLE_SESSION, ServiceBusClient, ServiceBusMessage
from azure.servicebus.exceptions import OperationTimeoutError, ServiceBusError
from dotenv import load_dotenv

load_dotenv()

QUEUE = os.environ["SESSION_QUEUE_NAME"]

# (session id, page): the pages of the two documents are interleaved on purpose.
PAGES = [
    ("doc-001", "page-1"),
    ("doc-002", "page-1"),
    ("doc-001", "page-2"),
    ("doc-002", "page-2"),
    ("doc-001", "page-3"),
]

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    with client.get_queue_sender(QUEUE) as sender:
        for session_id, page in PAGES:
            sender.send_messages(ServiceBusMessage(page, session_id=session_id))
        print(f"Sent {len(PAGES)} pages, interleaved, in two sessions.")

        # No session_id on a queue that has sessions on: the service refuses the message.
        try:
            sender.send_messages(ServiceBusMessage("page without a session"))
        except ServiceBusError as error:
            print(f"A message without a session_id was refused: {type(error).__name__}")

    received = {}
    while True:
        try:
            # Accept the next session that has messages. max_wait_time is how long to wait for a session to connect to.
            with client.get_queue_receiver(QUEUE, session_id=NEXT_AVAILABLE_SESSION, max_wait_time=5) as receiver:
                session_id = receiver.session.session_id
                for message in receiver:  # stops after 5 seconds with no new message in this session
                    received.setdefault(session_id, []).append(str(message))
                    receiver.complete_message(message)
        except OperationTimeoutError:
            break  # no session has messages left

for session_id, pages in sorted(received.items()):
    print(f"Session {session_id}: {', '.join(pages)}")
