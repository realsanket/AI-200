#!/usr/bin/env bash
# Makes what the Cosmos DB change feed lab starts from: a Cosmos DB account, the database support, the containers
# conversations and leases, and your data role on the account.
#
#   ./start-at.sh cosmos [resource-group] [location]
#
# The group and the location are taken from .env when setup.sh has written it, else rg-demo-ai200-functions and eastus2.
# Run it as often as you like: what is already there is used again, and the other lines of .env are kept.
# Add FREE_TIER=true in front if your subscription has no free-tier Cosmos DB account yet. Needs: az login.
set -euo pipefail

STAGE="${1:-}"
if [ "$STAGE" != cosmos ]; then echo "usage: ./start-at.sh cosmos [resource-group] [location]" >&2; exit 2; fi
cd "$(dirname "$0")"

# What .env says about one setting, or nothing.
from_env() { [ -f .env ] && sed -n "s/^$1=//p" .env | tail -n 1 || true; }

GROUP="${2:-$(from_env RESOURCE_GROUP)}"
GROUP="${GROUP:-rg-demo-ai200-functions}"
LOCATION="${3:-$(from_env LOCATION)}"
LOCATION="${LOCATION:-eastus2}"
DATABASE=support

if [ "$(az group exists --name "$GROUP" --output tsv)" != true ]; then
  az group create --name "$GROUP" --location "$LOCATION" --output none
fi

# The account of an earlier run is used again, so that a second run does not make a second account that costs money.
ACCOUNT="$(az cosmosdb list --resource-group "$GROUP" \
  --query "[?starts_with(name, 'cosmos-sketchcart-')].name | [0]" --output tsv)"
if [ -z "$ACCOUNT" ]; then
  ACCOUNT="cosmos-sketchcart-${RANDOM}${RANDOM}"  # unique across Azure: lowercase letters, digits and hyphens
  echo "Creating the Cosmos DB account $ACCOUNT (this takes several minutes)"
  az cosmosdb create --name "$ACCOUNT" --resource-group "$GROUP" \
    --locations regionName="$LOCATION" failoverPriority=0 --default-consistency-level Session \
    --enable-free-tier "${FREE_TIER:-false}" --output none
fi

if [ "$(az cosmosdb sql database exists --account-name "$ACCOUNT" --resource-group "$GROUP" \
      --name "$DATABASE" --output tsv)" != true ]; then
  az cosmosdb sql database create --account-name "$ACCOUNT" --resource-group "$GROUP" --name "$DATABASE" --output none
fi

# container <name> <partition key path>
container() {
  if [ "$(az cosmosdb sql container exists --account-name "$ACCOUNT" --resource-group "$GROUP" \
        --database-name "$DATABASE" --name "$1" --output tsv)" != true ]; then
    az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
      --database-name "$DATABASE" --name "$1" --partition-key-path "$2" --throughput 400 --output none
  fi
}
container conversations /conversationId
container leases /id  # the lease container of the change feed: its partition key must be /id

# The data role "Cosmos DB Built-in Data Contributor": the function on your machine signs in as you.
ME="$(az ad signed-in-user show --query id --output tsv)"
ROLE=00000000-0000-0000-0000-000000000002
HAS_ROLE="$(az cosmosdb sql role assignment list --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --query "length([?principalId=='$ME' && ends_with(roleDefinitionId, '$ROLE')])" --output tsv)"
if [ "$HAS_ROLE" = 0 ]; then
  az cosmosdb sql role assignment create --account-name "$ACCOUNT" --resource-group "$GROUP" \
    --role-definition-id "$ROLE" --principal-id "$ME" --scope "/" --output none
fi

ENDPOINT="$(az cosmosdb show --name "$ACCOUNT" --resource-group "$GROUP" --query documentEndpoint --output tsv)"

# Keep every other line of .env; replace only the Cosmos DB lines.
touch .env
grep -vE '^(COSMOS_ACCOUNT|COSMOS_ENDPOINT)=' .env > .env.new || true
grep -q '^RESOURCE_GROUP=' .env.new || echo "RESOURCE_GROUP=$GROUP" >> .env.new
grep -q '^LOCATION=' .env.new || echo "LOCATION=$LOCATION" >> .env.new
{ echo "COSMOS_ACCOUNT=$ACCOUNT"; echo "COSMOS_ENDPOINT=$ENDPOINT"; } >> .env.new
mv .env.new .env

echo "Ready for the lab: $STAGE. Account: $ACCOUNT. Now run: set -a; source .env; set +a"
echo "A new data role can take a few minutes to apply."
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
