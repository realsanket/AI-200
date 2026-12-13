#!/usr/bin/env bash
# Makes everything this section starts from, so the lecture can show only the scaling: a resource group, a Service Bus
# namespace with the queue document-jobs, a container registry holding the worker image (built in the cloud), a Container
# Apps environment, and a user-assigned managed identity that can pull the image and receive from the queue. It also lets
# you send to the queue, and writes the values the scripts and the README commands use into .env.
#
#   ./setup.sh [resource-group] [location]
set -euo pipefail

GROUP="${1:-rg-demo-ai200-m5-keda}"
LOCATION="${2:-eastus2}"
SUFFIX="${RANDOM}${RANDOM}"
NAMESPACE="ai200-keda-${SUFFIX}"      # unique across Azure: letters, numbers and hyphens
REGISTRY="ai200keda${SUFFIX}"         # unique across Azure: letters and digits only
ENVIRONMENT="ai200-keda-env"
IDENTITY="ai200-keda-worker"
QUEUE="document-jobs"
HERE="$(cd "$(dirname "$0")" && pwd)"

# Builds an image in the registry with ACR Tasks. Task runs are paused on Azure free credits: there, the image is built
# with Docker on this machine and pushed instead.    build <name:tag> <folder> [--build-arg NAME=VALUE ...]
build() {
  local image=$1 folder=$2
  shift 2
  if ! az acr build --registry "$REGISTRY" --image "$image" "$@" "$folder"; then
    echo "ACR Tasks did not run: building $image with Docker on this machine instead."
    az acr login --name "$REGISTRY"
    docker build --platform linux/amd64 --tag "$REGISTRY.azurecr.io/$image" "$@" "$folder"
    docker push "$REGISTRY.azurecr.io/$image"
  fi
}

# The scale rule's managed identity flag is in preview, so the extension is installed with preview features on.
az extension add --name containerapp --upgrade --allow-preview true --only-show-errors
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait

az group create --name "$GROUP" --location "$LOCATION" --output none

az servicebus namespace create --resource-group "$GROUP" --name "$NAMESPACE" --location "$LOCATION" --sku Standard --output none
az servicebus queue create --resource-group "$GROUP" --namespace-name "$NAMESPACE" --name "$QUEUE" --output none

az acr create --resource-group "$GROUP" --name "$REGISTRY" --sku Basic --output none
build document-worker:1.0 "$HERE/worker"

az containerapp env create --resource-group "$GROUP" --name "$ENVIRONMENT" --location "$LOCATION" --output none

az identity create --resource-group "$GROUP" --name "$IDENTITY" --output none
IDENTITY_ID=$(az identity show --resource-group "$GROUP" --name "$IDENTITY" --query id --output tsv)
IDENTITY_CLIENT_ID=$(az identity show --resource-group "$GROUP" --name "$IDENTITY" --query clientId --output tsv)
IDENTITY_PRINCIPAL_ID=$(az identity show --resource-group "$GROUP" --name "$IDENTITY" --query principalId --output tsv)
REGISTRY_ID=$(az acr show --name "$REGISTRY" --query id --output tsv)
NAMESPACE_ID=$(az servicebus namespace show --resource-group "$GROUP" --name "$NAMESPACE" --query id --output tsv)
USER_ID=$(az ad signed-in-user show --query id --output tsv)

# The identity pulls the image (AcrPull) and receives jobs (Data Receiver). The Container Apps scale rule reads the
# queue with the same identity. You get Data Sender, so send-jobs.py can fill the queue.
az role assignment create --assignee-object-id "$IDENTITY_PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$REGISTRY_ID" --output none
az role assignment create --assignee-object-id "$IDENTITY_PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role "Azure Service Bus Data Receiver" --scope "$NAMESPACE_ID" --output none
az role assignment create --assignee-object-id "$USER_ID" --assignee-principal-type User \
  --role "Azure Service Bus Data Sender" --scope "$NAMESPACE_ID" --output none

cat > "$HERE/.env" <<EOF
SERVICEBUS_FULLY_QUALIFIED_NAMESPACE=${NAMESPACE}.servicebus.windows.net
SERVICEBUS_NAMESPACE=${NAMESPACE}
QUEUE_NAME=${QUEUE}
RESOURCE_GROUP=${GROUP}
ENVIRONMENT=${ENVIRONMENT}
REGISTRY=${REGISTRY}
IDENTITY_ID=${IDENTITY_ID}
IDENTITY_CLIENT_ID=${IDENTITY_CLIENT_ID}
EOF

echo
echo "Resource group:  $GROUP"
echo "Service Bus:     $NAMESPACE.servicebus.windows.net (queue: $QUEUE)"
echo "Registry:        $REGISTRY.azurecr.io (image: document-worker:1.0)"
echo "Environment:     $ENVIRONMENT"
echo "Identity:        $IDENTITY"
echo "Settings written to $HERE/.env"
echo "Role assignments take a few minutes to take effect."
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
