#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh publish [resource-group] [location]   the function, the custom topic and the subscription between them
#   ./start-at.sh filter  [resource-group] [location]   the same, with your role on the topic and its endpoint in .env
#
# Needs what setup.sh needs, and Azure Functions Core Tools (func). Writes .env.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in publish|filter) ;; *) echo "usage: ./start-at.sh publish|filter [resource-group] [location]" >&2; exit 2 ;; esac
shift
cd "$(dirname "$0")"
./setup.sh "$@"
source .env

(cd functions/eventgrid-trigger && func azure functionapp publish "$FUNCTION_APP")

az eventgrid topic create --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --location "$LOCATION" --output none
TOPIC_ID="$(az eventgrid topic show --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --query id --output tsv)"
FUNCTION_ID="$(az functionapp function show --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" \
  --function-name process_document_event --query id --output tsv)"
az eventgrid event-subscription create --name documents-to-function \
  --source-resource-id "$TOPIC_ID" --endpoint "$FUNCTION_ID" --endpoint-type azurefunction --output none
printf 'TOPIC_ID=%s\nFUNCTION_ID=%s\n' "$TOPIC_ID" "$FUNCTION_ID" >> .env

if [ "$STAGE" = filter ]; then
  az role assignment create --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
    --assignee-principal-type User --role "EventGrid Data Sender" --scope "$TOPIC_ID" --output none
  echo "EVENTGRID_TOPIC_ENDPOINT=$(az eventgrid topic show --resource-group "$RESOURCE_GROUP" --name "$TOPIC_NAME" --query endpoint --output tsv)" >> .env
fi

echo "Ready for the lab: $STAGE. Now run: set -a; source .env; set +a"
echo "A new role can take a few minutes to apply."
