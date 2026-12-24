#!/usr/bin/env bash
# Makes everything this section starts from, so the labs can show only the scaling: a resource group, a Service Bus
# namespace with the queue document-jobs, a storage account with a queue of the same name, a container registry holding
# the worker image (built in the cloud), a Container Apps environment, and a user-assigned managed identity that can pull
# the image and receive from both queues. It also lets you send to both queues, and writes the values the scripts and the
# README commands use into .env.
#
#   ./setup.sh [resource-group] [location]
set -euo pipefail

GROUP="${1:-rg-demo-ai200-keda}"
LOCATION="${2:-eastus2}"
SUFFIX="${RANDOM}${RANDOM}"  # new names get this: they must be unique across Azure
ENVIRONMENT="sketchcart-env"
IDENTITY="sketchcart-worker"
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

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

az group create --name "$GROUP" --location "$LOCATION" --output none

NAMESPACE="$(made Microsoft.ServiceBus/namespaces sb-sketchcart-)"
if [ -z "$NAMESPACE" ]; then
  NAMESPACE="sb-sketchcart-$SUFFIX"
  az servicebus namespace create --resource-group "$GROUP" --name "$NAMESPACE" --location "$LOCATION" --sku Standard --output none
fi
az servicebus queue create --resource-group "$GROUP" --namespace-name "$NAMESPACE" --name "$QUEUE" --output none

STORAGE="$(made Microsoft.Storage/storageAccounts stsketchcart)"
if [ -z "$STORAGE" ]; then
  STORAGE="stsketchcart$SUFFIX"
  az storage account create --resource-group "$GROUP" --name "$STORAGE" --location "$LOCATION" --sku Standard_LRS --output none
fi

REGISTRY="$(made Microsoft.ContainerRegistry/registries sketchcartkeda)"
if [ -z "$REGISTRY" ]; then
  REGISTRY="sketchcartkeda$SUFFIX"
  az acr create --resource-group "$GROUP" --name "$REGISTRY" --sku Basic --output none
fi
build document-worker:1.0 "$HERE/worker"

if [ -z "$(made Microsoft.App/managedEnvironments "$ENVIRONMENT")" ]; then
  az containerapp env create --resource-group "$GROUP" --name "$ENVIRONMENT" --location "$LOCATION" --output none
fi

az identity create --resource-group "$GROUP" --name "$IDENTITY" --output none
IDENTITY_ID=$(az identity show --resource-group "$GROUP" --name "$IDENTITY" --query id --output tsv)
IDENTITY_CLIENT_ID=$(az identity show --resource-group "$GROUP" --name "$IDENTITY" --query clientId --output tsv)
IDENTITY_PRINCIPAL_ID=$(az identity show --resource-group "$GROUP" --name "$IDENTITY" --query principalId --output tsv)
REGISTRY_ID=$(az acr show --name "$REGISTRY" --query id --output tsv)
STORAGE_ID=$(az storage account show --resource-group "$GROUP" --name "$STORAGE" --query id --output tsv)
NAMESPACE_ID=$(az servicebus namespace show --resource-group "$GROUP" --name "$NAMESPACE" --query id --output tsv)
USER_ID=$(az ad signed-in-user show --query id --output tsv)

# The identity pulls the image (AcrPull) and receives jobs (Data Receiver). The Container Apps scale rule reads the
# queue with the same identity. You get Data Sender, so send-jobs.py can fill the queue.
# On the storage account, the identity and you both get Storage Queue Data Contributor: it reads the queue's length,
# sends, receives and deletes messages, and creates the queue.
az role assignment create --assignee-object-id "$IDENTITY_PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$REGISTRY_ID" --output none
az role assignment create --assignee-object-id "$IDENTITY_PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role "Azure Service Bus Data Receiver" --scope "$NAMESPACE_ID" --output none
az role assignment create --assignee-object-id "$USER_ID" --assignee-principal-type User \
  --role "Azure Service Bus Data Sender" --scope "$NAMESPACE_ID" --output none
az role assignment create --assignee-object-id "$IDENTITY_PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role "Storage Queue Data Contributor" --scope "$STORAGE_ID" --output none
az role assignment create --assignee-object-id "$USER_ID" --assignee-principal-type User \
  --role "Storage Queue Data Contributor" --scope "$STORAGE_ID" --output none

# The queue is created through the data plane, signed in as you, so the role above has to be in effect first.
# A new role assignment can take a few minutes: try again for a while.
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12; do
  if az storage queue create --account-name "$STORAGE" --name "$QUEUE" --auth-mode login --output none 2>/dev/null; then
    break
  fi
  if [ "$attempt" -eq 12 ]; then
    echo "The storage queue could not be created. Wait a few minutes for the role assignment, then run:" >&2
    echo "  az storage queue create --account-name $STORAGE --name $QUEUE --auth-mode login" >&2
    exit 1
  fi
  echo "Waiting for the Storage Queue Data Contributor role to take effect (try $attempt of 12)..."
  sleep 20
done

cat > "$HERE/.env" <<EOF
SERVICEBUS_FULLY_QUALIFIED_NAMESPACE=${NAMESPACE}.servicebus.windows.net
SERVICEBUS_NAMESPACE=${NAMESPACE}
QUEUE_NAME=${QUEUE}
STORAGE_ACCOUNT=${STORAGE}
RESOURCE_GROUP=${GROUP}
ENVIRONMENT=${ENVIRONMENT}
REGISTRY=${REGISTRY}
IDENTITY_ID=${IDENTITY_ID}
IDENTITY_CLIENT_ID=${IDENTITY_CLIENT_ID}
EOF

echo
echo "Resource group:  $GROUP"
echo "Service Bus:     $NAMESPACE.servicebus.windows.net (queue: $QUEUE)"
echo "Storage queue:   $STORAGE (queue: $QUEUE)"
echo "Registry:        $REGISTRY.azurecr.io (image: document-worker:1.0)"
echo "Environment:     $ENVIRONMENT"
echo "Identity:        $IDENTITY"
echo "Settings written to $HERE/.env"
echo "Role assignments take a few minutes to take effect."
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
