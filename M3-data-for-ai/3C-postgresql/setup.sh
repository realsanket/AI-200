#!/usr/bin/env bash
# Starting state for this section: the models its labs call, made off camera.
# Creates an Azure OpenAI resource with an embedding deployment and a chat deployment, gives you the role
# to call them with Microsoft Entra, and writes the values the scripts need into .env.
# It does not create the PostgreSQL server: you create that in the first lab.
#
#   ./setup.sh [resource-group] [location]      defaults: rg-demo-ai200-postgres  eastus2
#
# To use other models: EMBEDDING_MODEL=... CHAT_MODEL=... CHAT_MODEL_VERSION=... ./setup.sh
set -euo pipefail

GROUP="${1:-rg-demo-ai200-postgres}"
LOCATION="${2:-eastus2}"
EMBEDDING_MODEL="${EMBEDDING_MODEL:-text-embedding-3-small}"
EMBEDDING_MODEL_VERSION="${EMBEDDING_MODEL_VERSION:-1}"
CHAT_MODEL="${CHAT_MODEL:-gpt-5.4-mini}"
CHAT_MODEL_VERSION="${CHAT_MODEL_VERSION:-2026-03-17}"
CAPACITY="${CAPACITY:-10}"  # thousands of tokens per minute, for each deployment


# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

az group create --name "$GROUP" --location "$LOCATION" --output none
# The name is also the resource's custom domain, which Microsoft Entra sign-in needs.
RESOURCE="$(made Microsoft.CognitiveServices/accounts oai-sketchcart-pg-)"
if [ -z "$RESOURCE" ]; then
  RESOURCE="oai-sketchcart-pg-${RANDOM}${RANDOM}"
  az cognitiveservices account create --name "$RESOURCE" --resource-group "$GROUP" --location "$LOCATION" \
    --kind OpenAI --sku S0 --custom-domain "$RESOURCE" --yes --output none
fi

# The deployment name is what the scripts pass as the model; here it is the model's name.
deploy() {
  az cognitiveservices account deployment create --name "$RESOURCE" --resource-group "$GROUP" \
    --deployment-name "$1" --model-name "$1" --model-version "$2" \
    --model-format OpenAI --sku-name GlobalStandard --sku-capacity "$CAPACITY" --output none
}
deploy "$EMBEDDING_MODEL" "$EMBEDDING_MODEL_VERSION"
# Only the last RAG lab calls the chat model, and without one its script prints the prompt. So a refusal here does not stop the setup.
CHAT_DEPLOYMENT="$CHAT_MODEL"
if ! deploy "$CHAT_MODEL" "$CHAT_MODEL_VERSION"; then
  CHAT_DEPLOYMENT=""
  echo "Note: $CHAT_MODEL could not be deployed (the message above says why). CHAT_DEPLOYMENT stays empty in .env, and every lab works except the generated answer." >&2
fi

# Microsoft Entra sign-in: your user may call the deployments. A new role assignment can take a few minutes to apply.
ACCOUNT_ID="$(az cognitiveservices account show --name "$RESOURCE" --resource-group "$GROUP" --query id --output tsv)"
az role assignment create --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --role "Cognitive Services OpenAI User" --scope "$ACCOUNT_ID" --output none

ENDPOINT="$(az cognitiveservices account show --name "$RESOURCE" --resource-group "$GROUP" --query properties.endpoint --output tsv)"
ENV_FILE="$(dirname "$0")/.env"
if grep -q '^PGHOST=' "$ENV_FILE" 2>/dev/null; then
  echo "Note: the old .env had your PostgreSQL settings. This run writes .env again without them. start-at.sh adds them itself; after setup.sh alone, add PGHOST, PGDATABASE, PGUSER, GROUP and SERVER once more (see the README)." >&2
fi
cat > "$ENV_FILE" <<EOF
LOCATION=$LOCATION
AZURE_OPENAI_ENDPOINT=${ENDPOINT%/}
EMBEDDING_DEPLOYMENT=$EMBEDDING_MODEL
CHAT_DEPLOYMENT=$CHAT_DEPLOYMENT
EOF

echo "Azure OpenAI resource: $RESOURCE (embeddings: $EMBEDDING_MODEL, chat: ${CHAT_DEPLOYMENT:-none})"
echo "Wrote .env. The PostgreSQL settings (PGHOST, PGDATABASE, PGUSER) are added in the first lab."
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
