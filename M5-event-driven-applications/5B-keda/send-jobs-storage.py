"""Fill the Storage queue with document jobs, so the second worker has something to scale on.

Shows: the same jobs as send-jobs.py, put on an Azure Storage queue instead of a Service Bus queue. A Storage queue
message is plain text, so the job is sent as its JSON string; there is no batch and no message_id.
Needs: the "Storage Queue Data Contributor" role on the storage account (setup.sh gives it to you), and the .env that
setup.sh wrote.
Run: python send-jobs-storage.py [count]    (35 jobs by default)
"""
import json
import os
import sys

from azure.identity import DefaultAzureCredential
from azure.storage.queue import QueueClient
from dotenv import load_dotenv

load_dotenv()

count = int(sys.argv[1]) if len(sys.argv) > 1 else 35

queue = QueueClient(
    account_url=f"https://{os.environ['STORAGE_ACCOUNT']}.queue.core.windows.net",
    queue_name=os.environ["QUEUE_NAME"],
    credential=DefaultAzureCredential(),
)

for n in range(1, count + 1):
    job = {"jobId": f"job-{100 + n}", "documentId": f"doc-{n:03d}", "operation": "summarize"}
    queue.send_message(json.dumps(job))

print(f"Sent {count} jobs to the Storage queue {os.environ['QUEUE_NAME']}.")
