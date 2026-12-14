"""Ask for a summary and get the answer back on a different queue, tied to the request.

Shows: request-reply over two queues. The requester sends to document-requests and says where the answer should go
(reply_to) and which session of that queue (reply_to_session_id). The worker copies the request's message_id into the
reply's correlation_id, and the reply_to_session_id into the reply's session_id. The requester receives only its own
session of the reply queue, so several requesters can share one reply queue without reading each other's answers.
The reply queue is document-sessions from the previous file, because it has sessions on. The request queue does not need them.
Needs: the "Azure Service Bus Data Sender" and "Azure Service Bus Data Receiver" roles on the namespace, and the
document-requests and document-sessions queues from the README (REQUEST_QUEUE_NAME and SESSION_QUEUE_NAME in .env).
Run: python 12-request-reply.py
"""
import json
import os

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from dotenv import load_dotenv

load_dotenv()

REQUEST_QUEUE = os.environ["REQUEST_QUEUE_NAME"]
REPLY_QUEUE = os.environ["SESSION_QUEUE_NAME"]
CLIENT_SESSION = "client-A"  # this requester's own session of the reply queue

with ServiceBusClient(os.environ["SERVICEBUS_FULLY_QUALIFIED_NAMESPACE"], DefaultAzureCredential()) as client:
    # The requester: send the request and say where the reply goes.
    with client.get_queue_sender(REQUEST_QUEUE) as sender:
        request = ServiceBusMessage(
            json.dumps({"documentId": "doc-001", "operation": "summarize"}),
            content_type="application/json",
            message_id="req-001",
            reply_to=REPLY_QUEUE,
            reply_to_session_id=CLIENT_SESSION,
        )
        sender.send_messages(request)
        print(f"Requester: sent req-001 to {REQUEST_QUEUE}, reply to {REPLY_QUEUE}, session {CLIENT_SESSION}")

    # The worker: receive the request, do the work, and answer to the queue and session the request names.
    with client.get_queue_receiver(REQUEST_QUEUE, max_wait_time=5) as receiver:
        for message in receiver.receive_messages(max_message_count=1, max_wait_time=5):
            document = json.loads(str(message))["documentId"]
            print(f"Worker: received {message.message_id}, summarizing {document}")
            reply = ServiceBusMessage(
                json.dumps({"documentId": document, "summary": "A short summary of the document."}),
                content_type="application/json",
                correlation_id=message.message_id,  # ties the reply to the request
                session_id=message.reply_to_session_id,  # puts the reply in the requester's session
                application_properties={"kind": "summary-ready"},
            )
            with client.get_queue_sender(message.reply_to) as reply_sender:
                reply_sender.send_messages(reply)
            receiver.complete_message(message)
            print(f"Worker: replied to {message.reply_to}, session {message.reply_to_session_id}")

    # The requester again: receive only its own session of the reply queue, and check which request the reply answers.
    with client.get_queue_receiver(REPLY_QUEUE, session_id=CLIENT_SESSION, max_wait_time=5) as receiver:
        for message in receiver.receive_messages(max_message_count=1, max_wait_time=5):
            answer = json.loads(str(message))
            print(f"Requester: reply for {message.correlation_id}: {answer['summary']}")
            if message.correlation_id == "req-001":
                print("Requester: correlation_id matches the request id, so this answers req-001.")
            receiver.complete_message(message)
