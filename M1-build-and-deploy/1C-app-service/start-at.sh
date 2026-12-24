#!/usr/bin/env bash
# For starting later in this section: runs setup.sh, then makes the web app the earlier labs make, with the same
# commands. A plan and a web app that are still there are used again, so running it twice is harmless.
#
# Usage: ./start-at.sh version|settings [resource-group] [location]
#   version    "Deploy a new container image version to App Service": the app runs image 1.0
#   settings   "Configure environment variables and application secrets" and the labs after it: the app runs image 1.1
# Either way the app pulls with its managed identity, id-sketchcart-app: no password anywhere.
# Needs: the Azure CLI, signed in (`az login`), and Docker running if your subscription is on Azure free credits. The App Service plan bills while it exists.
set -euo pipefail

LAB="${1:-}"
case "$LAB" in
  version) TAG=1.0; shift ;;
  settings) TAG=1.1; shift ;;
  *) echo "Usage: ./start-at.sh version|settings [resource-group] [location]" >&2; exit 2 ;;
esac
cd "$(dirname "$0")"

# Writes one line of .env and keeps the other lines.    save <name> <value>
save() {
  local rest
  rest=$(grep -v "^$1=" .env || true)
  { if [ -n "$rest" ]; then printf '%s\n' "$rest"; fi; printf '%s=%s\n' "$1" "$2"; } > .env
}

./setup.sh "$@"
unset PLAN APP HOST
source .env

IDENTITY_ID=$(az identity show --resource-group "$RESOURCE_GROUP" --name id-sketchcart-app --query id --output tsv)
CLIENT_ID=$(az identity show --resource-group "$RESOURCE_GROUP" --name id-sketchcart-app --query clientId --output tsv)

# The web app: the one in .env, else the one in the resource group, else a new one.
APP="${APP:-}"
if [ -z "$APP" ]; then
  APP=$(az webapp list --resource-group "$RESOURCE_GROUP" --query "[0].name" --output tsv)
fi

# The lab "Deploy a private container using managed identity".
if [ -z "$APP" ]; then
  PLAN=$(az appservice plan list --resource-group "$RESOURCE_GROUP" --query "[0].name" --output tsv)
  if [ -z "$PLAN" ]; then
    PLAN=plan-sketchcart
    az appservice plan create --name "$PLAN" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" \
      --is-linux --sku B1 --output none
  fi
  APP="sketchcart-web-$RANDOM$RANDOM"
  az webapp create --resource-group "$RESOURCE_GROUP" --plan "$PLAN" --name "$APP" \
    --container-image-name "$LOGIN_SERVER/sketchcart-web:$TAG" \
    --assign-identity "$IDENTITY_ID" --acr-use-identity --acr-identity "$IDENTITY_ID" \
    --output none
else
  PLAN_ID=$(az webapp show --resource-group "$RESOURCE_GROUP" --name "$APP" --query appServicePlanId --output tsv)
  PLAN="${PLAN_ID##*/}"
  az webapp identity assign --resource-group "$RESOURCE_GROUP" --name "$APP" --identities "$IDENTITY_ID" --output none
  az webapp config set --resource-group "$RESOURCE_GROUP" --name "$APP" \
    --generic-configurations "{\"acrUseManagedIdentityCreds\": true, \"acrUserManagedIdentityID\": \"$CLIENT_ID\"}" \
    --output none
fi
save PLAN "$PLAN"
save APP "$APP"

az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" --settings WEBSITES_PORT=8000 --output none
# The image: 1.0, or 1.1 as after the lab "Deploy a new container image version to App Service".
az webapp config container set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --container-image-name "$LOGIN_SERVER/sketchcart-web:$TAG" --output none
HOST=$(az webapp show --resource-group "$RESOURCE_GROUP" --name "$APP" --query defaultHostName --output tsv)
save HOST "$HOST"

echo "Ready for the lab: $LAB"
echo "App:            https://$HOST (the first start can take a few minutes)"
echo "In a terminal:  source .env"
