#!/usr/bin/env bash
# Off-camera setup for section 5A: what the Container Apps lectures start from.
# Makes a resource group, a container registry that holds sketchcart-web:1.0 and sketchcart-web:2.0 (built in the cloud),
# a user-assigned managed identity that may pull from that registry, and a key vault with one fake secret that the same
# identity may read. Writes the names to .env.
#
#   ./setup.sh [resource-group] [location]
set -euo pipefail

GROUP="${1:-rg-demo-ai200-aca}"
LOCATION="${2:-eastus2}"
IDENTITY="id-sketchcart-pull"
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
# Pulling with a managed identity needs the registry to allow ARM audience tokens.
az acr config authentication-as-arm update --registry "$REGISTRY" --status enabled --output none

# One folder, two images: the build arguments set the tag and the version the page shows.
build sketchcart-web:1.0 sketchcart-web --build-arg IMAGE_TAG=1.0 --build-arg APP_VERSION=1.0
build sketchcart-web:2.0 sketchcart-web --build-arg IMAGE_TAG=2.0 --build-arg APP_VERSION=2.0

# An identity with no password, allowed to pull images (AcrPull) from this registry only.
IDENTITY_ID=$(az identity create --resource-group "$GROUP" --name "$IDENTITY" --query id --output tsv)
PRINCIPAL_ID=$(az identity show --ids "$IDENTITY_ID" --query principalId --output tsv)
REGISTRY_ID=$(az acr show --name "$REGISTRY" --query id --output tsv)
az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$REGISTRY_ID" --output none

# A key vault with one fake secret. Key Vault is taught in section 2A: this section only teaches the Container Apps
# reference to it.
VAULT="$(made Microsoft.KeyVault/vaults kv-sketchcart-)"
if [ -z "$VAULT" ]; then
  VAULT="kv-sketchcart-${RANDOM}${RANDOM}"
  az keyvault create --name "$VAULT" --resource-group "$GROUP" --location "$LOCATION" \
    --enable-rbac-authorization true --output none
fi
VAULT_ID=$(az keyvault show --name "$VAULT" --query id --output tsv)
az role assignment create --role "Key Vault Secrets Officer" \
  --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --scope "$VAULT_ID" --output none
# A new role assignment takes a few minutes to apply: try the write again until it works.
for attempt in 1 2 3 4 5 6 7 8 9 10; do
  az keyvault secret set --vault-name "$VAULT" --name backend-api-key --value "fake-backend-api-key-0001" \
    --output none 2>/dev/null && break
  [ "$attempt" = 10 ] && { echo "Could not store the secret: run ./setup.sh again in a few minutes."; exit 1; }
  sleep 20
done
# The app's identity may only read secret values (the Key Vault Secrets User role).
az role assignment create --role "Key Vault Secrets User" --assignee-object-id "$PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal --scope "$VAULT_ID" --output none

cat > .env <<ENV
RESOURCE_GROUP=$GROUP
LOCATION=$LOCATION
REGISTRY=$REGISTRY
IDENTITY_ID=$IDENTITY_ID
KEY_VAULT_NAME=$VAULT
SECRET_URI=https://$VAULT.vault.azure.net/secrets/backend-api-key
ENV

echo "Resource group: $GROUP"
echo "Registry:       $REGISTRY.azurecr.io  (images: sketchcart-web:1.0, sketchcart-web:2.0)"
echo "Identity:       $IDENTITY  (AcrPull on the registry)"
echo "Key vault:      $VAULT  (secret backend-api-key; the identity has Key Vault Secrets User)"
echo "The names are in .env. When you are done: az group delete --name $GROUP --yes --no-wait"
