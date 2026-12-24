#!/usr/bin/env bash
# Makes what this section starts from: a resource group, a small key vault that holds one fake AI API key, and a small
# Python web app that already runs on App Service. The Key Vault reference lecture points App Configuration at the vault,
# and the managed identity lab runs the web app as itself. This does NOT create the App Configuration store: that is the
# first lab.
#
#   ./setup.sh [resource-group] [location]
#
# Needs: the Azure CLI signed in (az login) and the zip command. The App Service plan bills while it exists.
set -euo pipefail

GROUP="${1:-rg-demo-ai200-appconfig}"
LOCATION="${2:-eastus2}"
SUFFIX="$RANDOM$RANDOM"  # new names are unique across Azure
SECRET_NAME="ai-api-key"
HERE="$(cd "$(dirname "$0")" && pwd)"
ZIP="$(mktemp -d)/webapp.zip"


# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

az group create --name "$GROUP" --location "$LOCATION" --output none
VAULT="$(made Microsoft.KeyVault/vaults kv-sketchcart-)"
if [ -z "$VAULT" ]; then
  VAULT="kv-sketchcart-$SUFFIX"
  az keyvault create --name "$VAULT" --resource-group "$GROUP" --location "$LOCATION" \
    --enable-rbac-authorization true --output none
fi

cat > "$HERE/.env" <<EOT
RESOURCE_GROUP=$GROUP
LOCATION=$LOCATION
KEY_VAULT_NAME=$VAULT
SECRET_URI=https://$VAULT.vault.azure.net/secrets/$SECRET_NAME
EOT

# With Azure RBAC, making the vault does not let you write secrets to it: give yourself the role that does.
VAULT_ID="$(az keyvault show --name "$VAULT" --query id --output tsv)"
az role assignment create --role "Key Vault Secrets Officer" \
  --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --scope "$VAULT_ID" --output none

# A new role assignment can take a few minutes to apply, so try again until the secret is stored.
for attempt in $(seq 1 18); do
  az keyvault secret set --vault-name "$VAULT" --name "$SECRET_NAME" --value "fake-ai-api-key-0001" \
    --output none 2>/dev/null && break
  [ "$attempt" -lt 18 ] || {
    echo "The role has not applied yet. In a few minutes, store the secret yourself:" >&2
    echo "  az keyvault secret set --vault-name $VAULT --name $SECRET_NAME --value fake-ai-api-key-0001" >&2
    exit 1
  }
  sleep 10
done

# The web app: App Service installs requirements.txt while it deploys, and starts a Flask app named app in app.py by itself.
PLAN="$(made Microsoft.Web/serverfarms plan-sketchcart-ac-)"
if [ -z "$PLAN" ]; then
  PLAN="plan-sketchcart-ac-$SUFFIX"
  az appservice plan create --name "$PLAN" --resource-group "$GROUP" --location "$LOCATION" --sku B1 --is-linux --output none
fi
APP="$(made Microsoft.Web/sites app-sketchcart-ac-)"
if [ -z "$APP" ]; then
  APP="app-sketchcart-ac-$SUFFIX"
  az webapp create --name "$APP" --resource-group "$GROUP" --plan "$PLAN" --runtime "PYTHON:3.13" --output none
fi
az webapp config appsettings set --name "$APP" --resource-group "$GROUP" \
  --settings SCM_DO_BUILD_DURING_DEPLOYMENT=true --output none
(cd "$HERE/webapp" && zip -qr "$ZIP" . -x '.??*' '__pycache__/*')
az webapp deploy --name "$APP" --resource-group "$GROUP" --src-path "$ZIP" --type zip --output none

HOST="$(az webapp show --name "$APP" --resource-group "$GROUP" --query defaultHostName --output tsv)"
printf 'VAULT_ID=%s\nWEB_APP_NAME=%s\nHOST=%s\n' "$VAULT_ID" "$APP" "$HOST" >> "$HERE/.env"

echo "Resource group: $GROUP"
echo "Key vault:      $VAULT  (secret: $SECRET_NAME, a fake key)"
echo "Web app:        https://$HOST  (it says AZURE_APPCONFIG_ENDPOINT is not set, yet)"
echo "Wrote $HERE/.env"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
