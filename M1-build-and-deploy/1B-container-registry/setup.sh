#!/usr/bin/env bash
# For starting later in this section, or for coming back after you deleted it: makes what its first two labs make, a
# resource group and a registry that holds sketchcart-web:1.0. It makes only what is missing, so running it twice is
# harmless. If you did those labs and still have the registry, you do not need it.
#
# Usage: ./setup.sh [resource-group] [location]
#   resource-group  default: the one that holds your registry, or rg-demo-ai200-m1-acr
#   location        default eastus2, used only when the resource group does not exist yet
# Needs: the Azure CLI, signed in (`az login`).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
WANTED_GROUP="${1:-}"

# One value from an .env file. Nothing when the file or the line is not there.    value <file> <name>
value() {
  [ -f "$1" ] || return 0
  sed -n "s/^$2=//p" "$1" | tail -n 1 | tr -d "\"'\r"
}

# Writes one line of .env and keeps the other lines.    save <name> <value>
save() {
  local rest=""
  [ -f "$HERE/.env" ] && rest=$(grep -v "^$1=" "$HERE/.env" || true)
  { if [ -n "$rest" ]; then printf '%s\n' "$rest"; fi; printf '%s=%s\n' "$1" "$2"; } > "$HERE/.env"
}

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

SUBSCRIPTION=$(az account show --query name --output tsv)
echo "Subscription:   $SUBSCRIPTION"

# The registry an earlier run or lab wrote down, if it still exists. An .env that points to a deleted one is ignored.
REGISTRY=""
GROUP=""
for file in "$HERE/.env" "$HERE/../1C-app-service/.env" "$HERE/../1D-acr-tasks/.env"; do
  name=$(value "$file" REGISTRY)
  [ -n "$name" ] || continue
  found=$(az acr list --query "[?name=='$name'] | [0].resourceGroup" --output tsv)
  if [ -n "$found" ] && { [ -z "$WANTED_GROUP" ] || [ "$found" = "$WANTED_GROUP" ]; }; then
    REGISTRY=$name
    GROUP=$found
    break
  fi
done
GROUP="${GROUP:-${WANTED_GROUP:-rg-demo-ai200-m1-acr}}"

GROUP_EXISTS=$(az group exists --name "$GROUP")
if [ "$GROUP_EXISTS" = true ]; then
  LOCATION=$(az group show --name "$GROUP" --query location --output tsv)
  # A registry that is in the group but in no .env (you made it in the portal, or lost the file).
  if [ -z "$REGISTRY" ]; then
    REGISTRY=$(az acr list --resource-group "$GROUP" --query "[0].name" --output tsv)
  fi
else
  LOCATION="${2:-eastus2}"
  az group create --name "$GROUP" --location "$LOCATION" --output none
fi

if [ -z "$REGISTRY" ]; then
  REGISTRY="sketchcart$RANDOM$RANDOM"  # a registry name is unique across Azure: lowercase letters and digits only
  az acr create --resource-group "$GROUP" --name "$REGISTRY" --sku Basic \
    --dnl-scope TenantReuse --role-assignment-mode rbac --output none
fi
LOGIN_SERVER=$(az acr show --name "$REGISTRY" --query loginServer --output tsv)

# A new registry means the old .env is out of date. Write it now, so a second run finds this registry.
if [ "$(value "$HERE/.env" REGISTRY)" != "$REGISTRY" ]; then rm -f "$HERE/.env"; fi
save RESOURCE_GROUP "$GROUP"
save LOCATION "$LOCATION"
save REGISTRY "$REGISTRY"
save LOGIN_SERVER "$LOGIN_SERVER"

# Image 1.0, only when it is not there yet. The build runs in Azure (no Docker needed), and the image is linux/amd64.
REPOSITORY=$(az acr repository list --name "$REGISTRY" --query "[?@=='sketchcart-web']" --output tsv)
TAG_1_0=""
if [ -n "$REPOSITORY" ]; then
  TAG_1_0=$(az acr repository show-tags --name "$REGISTRY" --repository sketchcart-web --query "[?@=='1.0']" --output tsv)
fi
if [ -z "$TAG_1_0" ]; then
  build sketchcart-web:1.0 "$HERE" --build-arg IMAGE_TAG=1.0
fi

echo "Resource group: $GROUP ($LOCATION)"
echo "Registry:       $REGISTRY ($LOGIN_SERVER)"
echo "Image:          $LOGIN_SERVER/sketchcart-web:1.0"
echo "Wrote .env. In a terminal: source .env"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
