#!/usr/bin/env bash
# Makes what this section starts from: a resource group and a small key vault that holds one fake AI API key.
# The Key Vault reference lecture points App Configuration at it. This does NOT create the App Configuration store:
# that is the first lab.
#
#   ./setup.sh [resource-group] [location]
#
# Needs: the Azure CLI signed in (az login).
set -euo pipefail

GROUP="${1:-rg-demo-ai200-m2-appconfig}"
LOCATION="${2:-eastus2}"
VAULT="kv-ai200-ac-$RANDOM$RANDOM"  # a vault name is unique across Azure: 3 to 24 characters
SECRET_NAME="ai-api-key"
HERE="$(cd "$(dirname "$0")" && pwd)"

az group create --name "$GROUP" --location "$LOCATION" --output none
az keyvault create --name "$VAULT" --resource-group "$GROUP" --location "$LOCATION" \
  --enable-rbac-authorization true --output none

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

echo "Resource group: $GROUP"
echo "Key vault:      $VAULT  (secret: $SECRET_NAME, a fake key)"
echo "Wrote $HERE/.env"
echo "When you are done: az group delete --name $GROUP --yes --no-wait"
