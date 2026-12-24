#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh queue  [resource-group] [location]   the namespace, the empty queue document-jobs and your two roles
#   ./start-at.sh jobs   [resource-group] [location]   the same, with the six jobs, two of them broken
#   ./start-at.sh settle [resource-group] [location]   the same, with job-101 and job-102 already received
#   ./start-at.sh failed [resource-group] [location]   the same, with job-103 completed: job-104, job-105 and job-106 wait
#
# Needs: az login, the right to assign roles, and the Python environment of the README, activated. Writes .env.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in queue|jobs|settle|failed) ;; *) echo "usage: ./start-at.sh queue|jobs|settle|failed [resource-group] [location]" >&2; exit 2 ;; esac
GROUP="${2:-rg-demo-ai200-servicebus}"
LOCATION="${3:-eastus2}"
cd "$(dirname "$0")"

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

az group create --name "$GROUP" --location "$LOCATION" --output none
NAMESPACE="$(made Microsoft.ServiceBus/namespaces sb-sketchcart-)"
if [ -z "$NAMESPACE" ]; then
  NAMESPACE="sb-sketchcart-${RANDOM}${RANDOM}"
  az servicebus namespace create --resource-group "$GROUP" --name "$NAMESPACE" --location "$LOCATION" --sku Standard --output none
else
  # The labs count messages and create their own queues and topic, so what an earlier run made is deleted. document-jobs
  # is made again below, empty.
  for QUEUE in document-jobs document-jobs-dedup document-sessions document-requests; do
    az servicebus queue delete --resource-group "$GROUP" --namespace-name "$NAMESPACE" --name "$QUEUE" --output none 2>/dev/null || true
  done
  az servicebus topic delete --resource-group "$GROUP" --namespace-name "$NAMESPACE" --name document-events --output none 2>/dev/null || true
fi
az servicebus queue create --resource-group "$GROUP" --namespace-name "$NAMESPACE" --name document-jobs --output none

NAMESPACE_ID="$(az servicebus namespace show --resource-group "$GROUP" --name "$NAMESPACE" --query id --output tsv)"
USER_ID="$(az ad signed-in-user show --query id --output tsv)"
for ROLE in "Azure Service Bus Data Sender" "Azure Service Bus Data Receiver"; do
  az role assignment create --assignee-object-id "$USER_ID" --assignee-principal-type User --role "$ROLE" --scope "$NAMESPACE_ID" --output none
done

cat > .env <<ENV
GROUP=$GROUP
NAMESPACE=$NAMESPACE
SERVICEBUS_FULLY_QUALIFIED_NAMESPACE=$NAMESPACE.servicebus.windows.net
QUEUE_NAME=document-jobs
TOPIC_NAME=document-events
ENV

if [ "$STAGE" != queue ]; then
  # New roles take a few minutes to apply: try until the first job is in.
  for attempt in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    python 01-send-job.py && break
    [ "$attempt" = 20 ] && { echo "The job could not be sent: the role may need more time. Run the script again." >&2; exit 1; }
    sleep 30
  done
  python 02-send-batch.py --malformed
fi
if [ "$STAGE" = settle ] || [ "$STAGE" = failed ]; then
  python 03-receive-peek-lock.py
  python 04-receive-and-delete.py
fi
if [ "$STAGE" = failed ]; then python 05-settle.py; fi

echo "Ready for the lab: $STAGE. Namespace: $NAMESPACE. Now run: set -a; source .env; set +a"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
