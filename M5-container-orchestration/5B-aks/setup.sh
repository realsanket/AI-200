#!/usr/bin/env bash
# Off-camera setup for section 5B: what the AKS lectures start from.
# Makes a resource group and a container registry that holds sketchcart-web:1.0 and sketchcart-web:2.0 (built in the cloud).
# The cluster is not made here: creating it is a lecture. Writes the names to .env.
#
#   ./setup.sh [resource-group] [location]
set -euo pipefail

GROUP="${1:-rg-demo-ai200-aks}"
LOCATION="${2:-eastus2}"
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

# AKS needs its resource provider registered in your subscription.
az provider register --namespace Microsoft.ContainerService --wait

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

az group create --name "$GROUP" --location "$LOCATION" --output none
REGISTRY="$(made Microsoft.ContainerRegistry/registries sketchcart)"
if [ -z "$REGISTRY" ]; then
  REGISTRY="sketchcart${RANDOM}${RANDOM}"
  az acr create --resource-group "$GROUP" --name "$REGISTRY" --sku Basic --output none
fi

# One folder, two images: the build arguments set the tag and the version the page shows.
build sketchcart-web:1.0 sketchcart-web --build-arg IMAGE_TAG=1.0 --build-arg APP_VERSION=1.0
build sketchcart-web:2.0 sketchcart-web --build-arg IMAGE_TAG=2.0 --build-arg APP_VERSION=2.0

cat > .env <<ENV
RESOURCE_GROUP=$GROUP
LOCATION=$LOCATION
REGISTRY=$REGISTRY
ENV

echo "Resource group: $GROUP"
echo "Registry:       $REGISTRY.azurecr.io  (images: sketchcart-web:1.0, sketchcart-web:2.0)"
echo "The names are in .env. When you are done: az group delete --name $GROUP --yes --no-wait"
