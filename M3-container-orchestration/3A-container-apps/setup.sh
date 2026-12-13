#!/usr/bin/env bash
# Off-camera setup for section 3A: what the Container Apps lectures start from.
# Makes a resource group, a container registry that holds version-page:1.0 and version-page:2.0 (built in the cloud),
# and a user-assigned managed identity that may pull from that registry. Writes the names to .env.
#
#   ./setup.sh [resource-group] [location]
set -euo pipefail

GROUP="${1:-rg-demo-ai200-m3-aca}"
LOCATION="${2:-eastus2}"
REGISTRY="craca${RANDOM}${RANDOM}"  # a registry name is unique across Azure: letters and digits only
IDENTITY="id-version-page-pull"
cd "$(dirname "$0")"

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

# Container Apps needs its CLI extension and two resource providers.
az extension add --name containerapp --upgrade --only-show-errors
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait

az group create --name "$GROUP" --location "$LOCATION" --output none
az acr create --resource-group "$GROUP" --name "$REGISTRY" --sku Basic --output none
# Pulling with a managed identity needs the registry to allow ARM audience tokens.
az acr config authentication-as-arm update --registry "$REGISTRY" --status enabled --output none

# One folder, two images: the build arguments set the tag and the version the page shows.
build version-page:1.0 version-page --build-arg IMAGE_TAG=1.0 --build-arg APP_VERSION=1.0
build version-page:2.0 version-page --build-arg IMAGE_TAG=2.0 --build-arg APP_VERSION=2.0

# An identity with no password, allowed to pull images (AcrPull) from this registry only.
IDENTITY_ID=$(az identity create --resource-group "$GROUP" --name "$IDENTITY" --query id --output tsv)
PRINCIPAL_ID=$(az identity show --ids "$IDENTITY_ID" --query principalId --output tsv)
REGISTRY_ID=$(az acr show --name "$REGISTRY" --query id --output tsv)
az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$REGISTRY_ID" --output none

cat > .env <<ENV
RESOURCE_GROUP=$GROUP
LOCATION=$LOCATION
REGISTRY=$REGISTRY
IDENTITY_ID=$IDENTITY_ID
ENV

echo "Resource group: $GROUP"
echo "Registry:       $REGISTRY.azurecr.io  (images: version-page:1.0, version-page:2.0)"
echo "Identity:       $IDENTITY  (AcrPull on the registry)"
echo "The names are in .env. When you are done: az group delete --name $GROUP --yes --no-wait"
