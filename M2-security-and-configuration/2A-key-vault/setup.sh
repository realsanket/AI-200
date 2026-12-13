#!/usr/bin/env bash
# Makes what this section starts from: a resource group and a small Python web app that already runs on App Service.
# App Service is taught in its own section, so the Key Vault videos start from it. This does NOT create the key vault:
# that is the first lab.
#
#   ./setup.sh [resource-group] [location]
#
# Needs: the Azure CLI signed in (az login) and the zip command. The App Service plan bills while it exists.
set -euo pipefail

GROUP="${1:-rg-demo-ai200-m2-keyvault}"
LOCATION="${2:-eastus2}"
SUFFIX="$RANDOM$RANDOM"  # names below are unique across Azure
PLAN="plan-ai200-kv-$SUFFIX"
APP="app-ai200-kv-$SUFFIX"
HERE="$(cd "$(dirname "$0")" && pwd)"
ZIP="$(mktemp -d)/webapp.zip"

az group create --name "$GROUP" --location "$LOCATION" --output none
az appservice plan create --name "$PLAN" --resource-group "$GROUP" --location "$LOCATION" --sku B1 --is-linux --output none
az webapp create --name "$APP" --resource-group "$GROUP" --plan "$PLAN" --runtime "PYTHON:3.13" --output none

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
EOF

echo "Resource group: $GROUP"
echo "Web app:        https://$HOST  (its page says AI_API_KEY is not configured, yet)"
echo "Wrote $HERE/.env"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
