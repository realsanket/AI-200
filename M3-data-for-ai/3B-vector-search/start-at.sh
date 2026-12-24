#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh container [resource-group] [location]   the embedding model is deployed, no container yet
#   ./start-at.sh store     [resource-group] [location]   the same, with the empty articles container
#   ./start-at.sh search    [resource-group] [location]   the same, with the five articles and their vectors
#
# Needs what setup.sh needs. The stage `search` also needs the Python environment of the README, activated.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in container|store|search) ;; *) echo "usage: ./start-at.sh container|store|search [resource-group] [location]" >&2; exit 2 ;; esac
shift
cd "$(dirname "$0")"
./setup.sh "$@"
source .env

# The Foundry resource of the group. One made in the portal has a name of its own, so it is found by its kind, not its name.
FOUNDRY="$(az cognitiveservices account list --resource-group "$GROUP" --query "[?kind=='AIServices'].name | [0]" --output tsv 2>/dev/null || true)"
if [ -z "$FOUNDRY" ]; then
  FOUNDRY="foundry-sketchcart-${RANDOM}${RANDOM}"
  az cognitiveservices account create --name "$FOUNDRY" --resource-group "$GROUP" \
    --kind AIServices --sku S0 --location "$LOCATION" --custom-domain "$FOUNDRY" \
    --assign-identity --allow-project-management true --output none
  az cognitiveservices account project create --name "$FOUNDRY" --resource-group "$GROUP" \
    --project-name vectors-project --location "$LOCATION" --output none
fi
az cognitiveservices account deployment create --name "$FOUNDRY" --resource-group "$GROUP" \
  --deployment-name text-embedding-3-small \
  --model-name text-embedding-3-small --model-version 1 --model-format OpenAI \
  --sku-capacity 1 --sku-name GlobalStandard --output none
az role assignment create --role "53ca6127-db72-4b80-b1b0-d745d6d5456d" \
  --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" --assignee-principal-type User \
  --scope "$(az cognitiveservices account show --name "$FOUNDRY" --resource-group "$GROUP" --query id --output tsv)" --output none
sed -i.bak "s|^AZURE_OPENAI_ENDPOINT=.*|AZURE_OPENAI_ENDPOINT=https://$FOUNDRY.openai.azure.com|" .env && rm -f .env.bak
echo "FOUNDRY=$FOUNDRY" >> .env

if [ "$STAGE" != container ]; then
  az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
    --database-name support --name articles --partition-key-path /id --throughput 400 \
    --vector-embeddings @vector-embedding-policy.json --idx @indexing-policy.json --output none
fi

if [ "$STAGE" = search ]; then
  # The new roles take a few minutes to apply: try until the articles are in.
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    python 03-store-embeddings.py && break
    [ "$attempt" = 10 ] && { echo "The articles could not be stored: run python 03-store-embeddings.py in a few minutes." >&2; exit 1; }
    sleep 30
  done
fi

echo "Ready for the lab: $STAGE. Now run: source .env"
