#!/usr/bin/env bash
# This section starts from a registry that already holds the image, because Azure Container Registry is taught in its
# own section. This script makes that starting point: a resource group, a registry, and the version page image built in
# it with `az acr build`. It makes no App Service resource: the labs create those.
#
# Usage: ./setup.sh [resource-group] [location]
#   resource-group  default rg-demo-ai200-m1-appsvc
#   location        default eastus2
# Needs: the Azure CLI, signed in (`az login`).
set -euo pipefail

GROUP="${1:-rg-demo-ai200-m1-appsvc}"
LOCATION="${2:-eastus2}"
REGISTRY="crai200$RANDOM$RANDOM"  # a registry name is unique across Azure: lowercase letters and digits only
HERE="$(cd "$(dirname "$0")" && pwd)"

# Builds an image in the registry with ACR Tasks. Task runs are paused on Azure free credits: there, the image is built
# with Docker on this machine and pushed instead.    build <name:tag> <folder> [--build-arg NAME=VALUE ...]
# The Docker fallback names the image with $LOGIN_SERVER, which is set below, before the first call. The registry is
# made with --dnl-scope TenantReuse, so its login server has a hash: it is not "$REGISTRY.azurecr.io".
build() {
  local image=$1 folder=$2
  shift 2
  if ! az acr build --registry "$REGISTRY" --image "$image" "$@" "$folder"; then
    echo "ACR Tasks did not run: building $image with Docker on this machine instead."
    az acr login --name "$REGISTRY"
    docker build --platform linux/amd64 --tag "$LOGIN_SERVER/$image" "$@" "$folder"
    docker push "$LOGIN_SERVER/$image"
  fi
}

az group create --name "$GROUP" --location "$LOCATION" --output none
az acr create --resource-group "$GROUP" --name "$REGISTRY" --sku Basic \
  --dnl-scope TenantReuse --role-assignment-mode rbac --output none
LOGIN_SERVER=$(az acr show --name "$REGISTRY" --query loginServer --output tsv)

# The build runs in Azure (no Docker needed on this machine), and the image is linux/amd64.
build version-page:1.0 "$HERE" --build-arg IMAGE_TAG=1.0

cat > "$HERE/.env" <<EOF
RESOURCE_GROUP=$GROUP
LOCATION=$LOCATION
REGISTRY=$REGISTRY
LOGIN_SERVER=$LOGIN_SERVER
EOF

echo "Resource group: $GROUP ($LOCATION)"
echo "Registry:       $REGISTRY ($LOGIN_SERVER)"
echo "Image:          $LOGIN_SERVER/version-page:1.0"
echo "Wrote .env. In a terminal: source .env"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
