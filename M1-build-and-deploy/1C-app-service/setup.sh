#!/usr/bin/env bash
# Makes what this section starts from: what Azure Container Registry's section leaves behind. A resource group, a
# registry with sketchcart-web:1.0 and 1.1, and the managed identity id-sketchcart-app with AcrPull on the registry.
# It takes your registry from the .env of that section when it still exists, and makes only what is missing, so it is
# the same command whether you continue, skip ahead or come back after deleting everything.
# It makes no App Service resource: the labs create those.
#
# Usage: ./setup.sh [resource-group] [location]
#   resource-group  default: the one that holds your registry, or rg-demo-ai200-m1-acr
#   location        default eastus2, used only when the resource group does not exist yet
# Needs: the Azure CLI, signed in (`az login`), and Docker running if your subscription is on Azure free credits.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IDENTITY=id-sketchcart-app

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

# The resource group, the registry and image 1.0.
"$HERE/../1B-container-registry/setup.sh" "$@"
SOURCE="$HERE/../1B-container-registry/.env"
GROUP=$(value "$SOURCE" RESOURCE_GROUP)
LOCATION=$(value "$SOURCE" LOCATION)
REGISTRY=$(value "$SOURCE" REGISTRY)
LOGIN_SERVER=$(value "$SOURCE" LOGIN_SERVER)

# A new registry means this folder's old .env, with its web app, is out of date.
if [ "$(value "$HERE/.env" REGISTRY)" != "$REGISTRY" ]; then rm -f "$HERE/.env"; fi
save RESOURCE_GROUP "$GROUP"
save LOCATION "$LOCATION"
save REGISTRY "$REGISTRY"
save LOGIN_SERVER "$LOGIN_SERVER"

# Forget a web app that was deleted, so that no command uses its old name.
APP=$(value "$HERE/.env" APP)
if [ -n "$APP" ]; then
  FOUND=$(az webapp list --resource-group "$GROUP" --query "[?name=='$APP'] | [0].name" --output tsv)
  if [ -z "$FOUND" ]; then
    REST=$(grep -v -E '^(PLAN|APP|HOST)=' "$HERE/.env")
    printf '%s\n' "$REST" > "$HERE/.env"
  fi
fi

# Image 1.1, only when it is not there yet.
TAG_1_1=$(az acr repository show-tags --name "$REGISTRY" --repository sketchcart-web --query "[?@=='1.1']" --output tsv)
if [ -z "$TAG_1_1" ]; then
  build sketchcart-web:1.1 "$HERE" --build-arg IMAGE_TAG=1.1
fi

# The app's identity and its one role: it may pull from this registry, nothing more.
PRINCIPAL_ID=$(az identity list --resource-group "$GROUP" --query "[?name=='$IDENTITY'] | [0].principalId" --output tsv)
if [ -z "$PRINCIPAL_ID" ]; then
  PRINCIPAL_ID=$(az identity create --resource-group "$GROUP" --name "$IDENTITY" --location "$LOCATION" \
    --query principalId --output tsv)
fi
REGISTRY_ID=$(az acr show --name "$REGISTRY" --query id --output tsv)
ROLE=$(az role assignment list --scope "$REGISTRY_ID" \
  --query "[?principalId=='$PRINCIPAL_ID' && roleDefinitionName=='AcrPull'] | [0].id" --output tsv)
if [ -z "$ROLE" ]; then
  # A new identity takes a moment to be known everywhere: naming its object ID and type avoids that wait.
  az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
    --role AcrPull --scope "$REGISTRY_ID" --output none
fi

echo "Images:         sketchcart-web:1.0 and 1.1"
echo "Identity:       $IDENTITY (AcrPull on the registry)"
echo "Wrote .env. In a terminal: source .env"
