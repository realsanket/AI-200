#!/usr/bin/env bash
# Starting state for the Event Grid section: a storage account with a dead-letter container and an uploads container, and
# an empty function app.
# Usage: ./setup.sh [resource-group] [location]
#   resource-group  default: rg-demo-ai200-m5-eventgrid
#   location        default: eastus2
# Needs the Azure CLI, signed in with `az login`, and openssl.
set -euo pipefail

RESOURCE_GROUP="${1:-rg-demo-ai200-m5-eventgrid}"
LOCATION="${2:-eastus2}"
NAME_SUFFIX="$(openssl rand -hex 3)"
STORAGE_ACCOUNT="stai200ev$NAME_SUFFIX"
FUNCTION_APP="func-ai200-eg-$NAME_SUFFIX"
DEADLETTER_CONTAINER="deadletters"
UPLOAD_CONTAINER="uploads"

cd "$(dirname "$0")"
ME="$(az ad signed-in-user show --query id --output tsv)"

echo "Registering the Event Grid resource provider"
az provider register --namespace Microsoft.EventGrid --wait

echo "Creating resource group $RESOURCE_GROUP in $LOCATION"
az group create --name "$RESOURCE_GROUP" --location "$LOCATION" --output none

echo "Creating storage account $STORAGE_ACCOUNT with containers $DEADLETTER_CONTAINER and $UPLOAD_CONTAINER"
az storage account create --name "$STORAGE_ACCOUNT" --location "$LOCATION" --resource-group "$RESOURCE_GROUP" \
  --sku Standard_LRS --allow-blob-public-access false --output none
az storage container-rm create --storage-account "$STORAGE_ACCOUNT" --name "$DEADLETTER_CONTAINER" --output none
az storage container-rm create --storage-account "$STORAGE_ACCOUNT" --name "$UPLOAD_CONTAINER" --output none
STORAGE_ID="$(az storage account show --name "$STORAGE_ACCOUNT" --resource-group "$RESOURCE_GROUP" --query id --output tsv)"
# So you can list and read the dead-lettered events, and upload a blob to the uploads container, from the CLI.
az role assignment create --assignee-object-id "$ME" --assignee-principal-type User \
  --role "Storage Blob Data Contributor" --scope "$STORAGE_ID" --output none

echo "Creating an empty function app $FUNCTION_APP on Flex Consumption"
az functionapp create --resource-group "$RESOURCE_GROUP" --name "$FUNCTION_APP" --storage-account "$STORAGE_ACCOUNT" \
  --flexconsumption-location "$LOCATION" --runtime python --runtime-version 3.13 --output none

cat > .env <<ENV
RESOURCE_GROUP=$RESOURCE_GROUP
LOCATION=$LOCATION
NAME_SUFFIX=$NAME_SUFFIX
STORAGE_ACCOUNT=$STORAGE_ACCOUNT
FUNCTION_APP=$FUNCTION_APP
DEADLETTER_CONTAINER=$DEADLETTER_CONTAINER
UPLOAD_CONTAINER=$UPLOAD_CONTAINER
ENV

echo
echo "Made in $RESOURCE_GROUP:"
echo "  Storage account  $STORAGE_ACCOUNT (containers $DEADLETTER_CONTAINER and $UPLOAD_CONTAINER)"
echo "  Function app     $FUNCTION_APP (no functions yet)"
echo "Wrote .env with these names. Load it in your shell with: set -a; source .env; set +a"
echo
echo "When you are done:"
echo "  az group delete --name $RESOURCE_GROUP --yes --no-wait"
