#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh container [resource-group] [location]   the account, the database and the empty conversations container
#   ./start-at.sh role      [resource-group] [location]   the same, and your data role
#   ./start-at.sh records   [resource-group] [location]   the same, with the trigger and the eight sample records
#
# Needs: az login. The stage `records` also needs the Python environment of the README, activated. Writes .env.
# Add FREE_TIER=true in front if your subscription has no free-tier Cosmos DB account yet.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in container|role|records) ;; *) echo "usage: ./start-at.sh container|role|records [resource-group] [location]" >&2; exit 2 ;; esac
GROUP="${2:-rg-demo-ai200-cosmos}"
LOCATION="${3:-eastus2}"
cd "$(dirname "$0")"

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

az group create --name "$GROUP" --location "$LOCATION" --output none
ACCOUNT="$(made Microsoft.DocumentDB/databaseAccounts cosmos-sketchcart-)"
if [ -z "$ACCOUNT" ]; then
  ACCOUNT="cosmos-sketchcart-${RANDOM}${RANDOM}"
  az cosmosdb create --name "$ACCOUNT" --resource-group "$GROUP" \
    --locations regionName="$LOCATION" failoverPriority=0 --default-consistency-level Session \
    --enable-free-tier "${FREE_TIER:-false}" --output none
fi
az cosmosdb sql database create --account-name "$ACCOUNT" --resource-group "$GROUP" --name support --output none
az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name conversations --partition-key-path /conversationId --throughput 400 --output none

cat > .env <<ENV
GROUP=$GROUP
LOCATION=$LOCATION
ACCOUNT=$ACCOUNT
COSMOS_ENDPOINT=$(az cosmosdb show --name "$ACCOUNT" --resource-group "$GROUP" --query documentEndpoint --output tsv)
COSMOS_DATABASE=support
COSMOS_CONTAINER=conversations
ENV

if [ "$STAGE" != container ]; then
  ME="$(az ad signed-in-user show --query id --output tsv)"
  ROLE=00000000-0000-0000-0000-000000000002  # Cosmos DB Built-in Data Contributor
  HAS_ROLE="$(az cosmosdb sql role assignment list --account-name "$ACCOUNT" --resource-group "$GROUP" \
    --query "length([?principalId=='$ME' && ends_with(roleDefinitionId, '$ROLE')])" --output tsv)"
  if [ "$HAS_ROLE" = 0 ]; then
    az cosmosdb sql role assignment create --account-name "$ACCOUNT" --resource-group "$GROUP" \
      --role-definition-id "$ROLE" --principal-id "$ME" --scope "/" --output none
  fi
fi

if [ "$STAGE" = records ]; then
  if ! az cosmosdb sql trigger show --account-name "$ACCOUNT" --resource-group "$GROUP" \
         --database-name support --container-name conversations --name setDefaultStatus --output none 2>/dev/null; then
    az cosmosdb sql trigger create --account-name "$ACCOUNT" --resource-group "$GROUP" \
      --database-name support --container-name conversations --name setDefaultStatus \
      --type Pre --operation Create --body @data/triggers/setDefaultStatus.js --output none
  fi
  # A new data role takes a few minutes to apply: try until the records are in.
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    python 02-create-read.py && break
    [ "$attempt" = 10 ] && { echo "The records could not be written: run python 02-create-read.py in a few minutes." >&2; exit 1; }
    sleep 30
  done
fi

echo "Ready for the lab: $STAGE. Account: $ACCOUNT. Now run: source .env"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
