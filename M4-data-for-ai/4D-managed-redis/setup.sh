#!/usr/bin/env bash
# Starting state for this section: the embedding model its labs call, made off camera.
# Creates an Azure OpenAI resource with an embedding deployment, gives you the role to call it with
# Microsoft Entra, and writes the values the scripts need into .env.
# It does not create the Redis cache: you create that in the first lab.
#
#   ./setup.sh [resource-group] [location]      defaults: rg-demo-ai200-m4-redis  eastus2
#
# To use another model: EMBEDDING_MODEL=... EMBEDDING_MODEL_VERSION=... ./setup.sh
set -euo pipefail

GROUP="${1:-rg-demo-ai200-m4-redis}"
LOCATION="${2:-eastus2}"
RESOURCE="oai-ai200-redis-${RANDOM}${RANDOM}"  # also the resource's custom domain, which Microsoft Entra sign-in needs
EMBEDDING_MODEL="${EMBEDDING_MODEL:-text-embedding-3-small}"
EMBEDDING_MODEL_VERSION="${EMBEDDING_MODEL_VERSION:-1}"
CAPACITY="${CAPACITY:-10}"  # thousands of tokens per minute

az group create --name "$GROUP" --location "$LOCATION" --output none
az cognitiveservices account create --name "$RESOURCE" --resource-group "$GROUP" --location "$LOCATION" \
  --kind OpenAI --sku S0 --custom-domain "$RESOURCE" --yes --output none

# The deployment name is what the scripts pass as the model; here it is the model's name.
az cognitiveservices account deployment create --name "$RESOURCE" --resource-group "$GROUP" \
  --deployment-name "$EMBEDDING_MODEL" --model-name "$EMBEDDING_MODEL" --model-version "$EMBEDDING_MODEL_VERSION" \
  --model-format OpenAI --sku-name GlobalStandard --sku-capacity "$CAPACITY" --output none

# Microsoft Entra sign-in: your user may call the deployment. A new role assignment can take a few minutes to apply.
ACCOUNT_ID="$(az cognitiveservices account show --name "$RESOURCE" --resource-group "$GROUP" --query id --output tsv)"
az role assignment create --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --role "Cognitive Services OpenAI User" --scope "$ACCOUNT_ID" --output none

ENDPOINT="$(az cognitiveservices account show --name "$RESOURCE" --resource-group "$GROUP" --query properties.endpoint --output tsv)"
cat > "$(dirname "$0")/.env" <<EOT
AZURE_OPENAI_ENDPOINT=${ENDPOINT%/}
EMBEDDING_DEPLOYMENT=$EMBEDDING_MODEL
EOT

echo "Azure OpenAI resource: $RESOURCE (embeddings: $EMBEDDING_MODEL)"
echo "Wrote .env. REDIS_HOST is added in the first lab."
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
