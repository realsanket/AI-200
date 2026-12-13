#!/usr/bin/env bash
# Off-camera setup for section 3B: what the AKS lectures start from.
# Makes a resource group and a container registry that holds version-page:1.0 and version-page:2.0 (built in the cloud).
# The cluster is not made here: creating it is a lecture. Writes the names to .env.
#
#   ./setup.sh [resource-group] [location]
set -euo pipefail

GROUP="${1:-rg-demo-ai200-m3-aks}"
LOCATION="${2:-eastus2}"
REGISTRY="craaks${RANDOM}${RANDOM}"  # a registry name is unique across Azure: letters and digits only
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

az group create --name "$GROUP" --location "$LOCATION" --output none
az acr create --resource-group "$GROUP" --name "$REGISTRY" --sku Basic --output none

# One folder, two images: the build arguments set the tag and the version the page shows.
build version-page:1.0 version-page --build-arg IMAGE_TAG=1.0 --build-arg APP_VERSION=1.0
build version-page:2.0 version-page --build-arg IMAGE_TAG=2.0 --build-arg APP_VERSION=2.0

cat > .env <<ENV
RESOURCE_GROUP=$GROUP
LOCATION=$LOCATION
REGISTRY=$REGISTRY
ENV

echo "Resource group: $GROUP"
echo "Registry:       $REGISTRY.azurecr.io  (images: version-page:1.0, version-page:2.0)"
echo "The names are in .env. When you are done: az group delete --name $GROUP --yes --no-wait"
