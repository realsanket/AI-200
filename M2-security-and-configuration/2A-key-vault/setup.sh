#!/usr/bin/env bash
# Makes what this section starts from: a resource group and SketchCart's small Python web app, already running on App Service.
# App Service is taught in its own section, so the Key Vault videos start from it. This does NOT create the key vault:
# that is the first lab.
#
#   ./setup.sh [resource-group] [location]
#
# Needs: the Azure CLI signed in (az login) and the zip command. The App Service plan bills while it exists.
set -euo pipefail

GROUP="${1:-rg-demo-ai200-keyvault}"
LOCATION="${2:-eastus2}"
SUFFIX="$RANDOM$RANDOM"  # new names are unique across Azure
HERE="$(cd "$(dirname "$0")" && pwd)"
ZIP="$(mktemp -d)/webapp.zip"


# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

az group create --name "$GROUP" --location "$LOCATION" --output none
PLAN="$(made Microsoft.Web/serverfarms plan-sketchcart-kv-)"
if [ -z "$PLAN" ]; then
  PLAN="plan-sketchcart-kv-$SUFFIX"
  az appservice plan create --name "$PLAN" --resource-group "$GROUP" --location "$LOCATION" --sku B1 --is-linux --output none
fi
APP="$(made Microsoft.Web/sites app-sketchcart-kv-)"
if [ -z "$APP" ]; then
  APP="app-sketchcart-kv-$SUFFIX"
  az webapp create --name "$APP" --resource-group "$GROUP" --plan "$PLAN" --runtime "PYTHON:3.13" --output none
fi

# App Service installs requirements.txt while it deploys, and starts a Flask app named app in app.py by itself.
az webapp config appsettings set --name "$APP" --resource-group "$GROUP" \
  --settings SCM_DO_BUILD_DURING_DEPLOYMENT=true --output none
(cd "$HERE/webapp" && zip -qr "$ZIP" . -x '.??*' '__pycache__/*')
az webapp deploy --name "$APP" --resource-group "$GROUP" --src-path "$ZIP" --type zip --output none

HOST="$(az webapp show --name "$APP" --resource-group "$GROUP" --query defaultHostName --output tsv)"

cat > "$HERE/.env" <<EOF
RESOURCE_GROUP=$GROUP
LOCATION=$LOCATION
WEB_APP_NAME=$APP
HOST=$HOST
EOF

echo "Resource group: $GROUP"
echo "Web app:        https://$HOST  (its page says AI_API_KEY is not configured, yet)"
echo "Wrote $HERE/.env"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
