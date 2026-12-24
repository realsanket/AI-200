#!/usr/bin/env bash
# Prepares what the observability sections (6A, 6B and 6C) start from, so the videos can start with the monitoring itself:
#   - a resource group,
#   - a Log Analytics workspace and a workspace-based Application Insights resource,
#   - a container registry that holds both images (api and backend), built in the cloud,
#   - an identity that may pull from the registry,
#   - a Container Apps environment that sends its logs to the workspace.
# It does not deploy the two apps: the first lab does that. It writes the values the labs use into .env.
#
#   ./setup.sh [resource-group] [location]
set -euo pipefail

GROUP="${1:-rg-demo-ai200-monitor}"
LOCATION="${2:-eastus2}"
HERE="$(cd "$(dirname "$0")" && pwd)"

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

# The names end in the same digits; those of an earlier run are used again.
OLD="$(made Microsoft.OperationalInsights/workspaces log-sketchcart-)"
SUFFIX="${OLD#log-sketchcart-}"
SUFFIX="${SUFFIX:-${RANDOM}${RANDOM}}"
WORKSPACE="log-sketchcart-${SUFFIX}"
APPINSIGHTS="appi-sketchcart-${SUFFIX}"
REGISTRY="sketchcartmon${SUFFIX}"  # a registry name is letters and digits only
IDENTITY="id-sketchcart-pull"
ENVIRONMENT="sketchcart-env"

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

az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait
az provider register --namespace Microsoft.Insights --wait
az extension add --name application-insights --yes  # the az monitor app-insights commands live in an extension

az group create --name "$GROUP" --location "$LOCATION" --output none

# Where logs and telemetry are stored. Application Insights data lands in this same workspace.
az monitor log-analytics workspace create --resource-group "$GROUP" --workspace-name "$WORKSPACE" \
  --location "$LOCATION" --output none
WORKSPACE_ID=$(az monitor log-analytics workspace show --resource-group "$GROUP" --workspace-name "$WORKSPACE" \
  --query customerId --output tsv)
WORKSPACE_RESOURCE_ID=$(az monitor log-analytics workspace show --resource-group "$GROUP" --workspace-name "$WORKSPACE" \
  --query id --output tsv)

az monitor app-insights component create --app "$APPINSIGHTS" --location "$LOCATION" --resource-group "$GROUP" \
  --kind web --application-type web --workspace "$WORKSPACE_RESOURCE_ID" --output none
CONNECTION_STRING=$(az monitor app-insights component show --app "$APPINSIGHTS" --resource-group "$GROUP" \
  --query connectionString --output tsv)

# The two apps as images, built in the cloud (Docker is needed only where ACR Tasks are paused).
if [ -z "$(made Microsoft.ContainerRegistry/registries "$REGISTRY")" ]; then
  az acr create --resource-group "$GROUP" --name "$REGISTRY" --sku Basic --output none
fi
build api:1.0 "$HERE/api"
build backend:1.0 "$HERE/backend"

# The container apps pull their images with this identity, so the registry needs no password.
az identity create --name "$IDENTITY" --resource-group "$GROUP" --output none
IDENTITY_ID=$(az identity show --name "$IDENTITY" --resource-group "$GROUP" --query id --output tsv)
PRINCIPAL_ID=$(az identity show --name "$IDENTITY" --resource-group "$GROUP" --query principalId --output tsv)
REGISTRY_ID=$(az acr show --name "$REGISTRY" --resource-group "$GROUP" --query id --output tsv)
az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$REGISTRY_ID" --output none

# The default for --logs-destination is changing, so it is stated here: send the logs to the workspace above.
if [ -z "$(made Microsoft.App/managedEnvironments "$ENVIRONMENT")" ]; then
  az containerapp env create --name "$ENVIRONMENT" --resource-group "$GROUP" --location "$LOCATION" \
    --logs-destination log-analytics --logs-workspace-id "$WORKSPACE_ID" --output none
fi

# The values the labs use. The connection string only says where telemetry goes; it is not a password,
# but this file stays on your machine (it is in .gitignore).
cat > "$HERE/.env" <<EOF
RESOURCE_GROUP="$GROUP"
REGISTRY="$REGISTRY"
IDENTITY_ID="$IDENTITY_ID"
ENVIRONMENT="$ENVIRONMENT"
WORKSPACE_ID="$WORKSPACE_ID"
APPLICATIONINSIGHTS_CONNECTION_STRING="$CONNECTION_STRING"
EOF

echo
echo "Resource group:        $GROUP ($LOCATION)"
echo "Log Analytics:         $WORKSPACE"
echo "Application Insights:  $APPINSIGHTS"
echo "Registry:              $REGISTRY.azurecr.io  (images: api:1.0, backend:1.0)"
echo "Pull identity:         $IDENTITY"
echo "Environment:           $ENVIRONMENT"
echo "Values written to:     $HERE/.env"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
