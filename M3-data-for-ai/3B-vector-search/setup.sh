#!/usr/bin/env bash
# Makes what this section starts from, off camera: a resource group, an Azure Cosmos DB for NoSQL account, a database,
# and a data role for you on the account. Cosmos DB itself is taught in its own section, so it is not repeated here.
# It does NOT make what this section teaches: the embedding model deployment and the vector-enabled container.
#
#   ./setup.sh [resource-group] [location]
#
# Defaults: resource group rg-demo-ai200-vectors, location eastus2. You must be signed in (az login).
set -euo pipefail

GROUP="${1:-rg-demo-ai200-vectors}"
LOCATION="${2:-eastus2}"
DATABASE=support
CONTAINER=articles                           # the container is made in the lab; only its name is written to .env
ENV_FILE="$(dirname "$0")/.env"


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
    --locations regionName="$LOCATION" failoverPriority=0 --output none
fi

az cosmosdb sql database create --account-name "$ACCOUNT" --resource-group "$GROUP" --name "$DATABASE" --output none

# The built-in "Cosmos DB Built-in Data Contributor" role lets you read and write items with `az login`: no key needed.
ME="$(az ad signed-in-user show --query id --output tsv)"
ROLE=00000000-0000-0000-0000-000000000002  # Cosmos DB Built-in Data Contributor
HAS_ROLE="$(az cosmosdb sql role assignment list --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --query "length([?principalId=='$ME' && ends_with(roleDefinitionId, '$ROLE')])" --output tsv)"
if [ "$HAS_ROLE" = 0 ]; then
  az cosmosdb sql role assignment create --account-name "$ACCOUNT" --resource-group "$GROUP" \
    --role-definition-id "$ROLE" --principal-id "$ME" --scope "/" --output none
fi

ENDPOINT="$(az cosmosdb show --name "$ACCOUNT" --resource-group "$GROUP" --query documentEndpoint --output tsv)"

cat > "$ENV_FILE" <<ENV
GROUP=$GROUP
LOCATION=$LOCATION
ACCOUNT=$ACCOUNT
COSMOS_ENDPOINT=$ENDPOINT
COSMOS_DATABASE=$DATABASE
COSMOS_CONTAINER=$CONTAINER

# Fill these in after the lab "Deploy an embedding model in Microsoft Foundry and generate our first embedding".
# Leave AZURE_OPENAI_ENDPOINT empty only if make-fixture.py has written data/embeddings.json with your own deployment.
AZURE_OPENAI_ENDPOINT=
EMBEDDING_DEPLOYMENT=text-embedding-3-small
ENV

echo "Resource group: $GROUP"
echo "Cosmos account: $ACCOUNT (database: $DATABASE)"
echo "Wrote $ENV_FILE"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
