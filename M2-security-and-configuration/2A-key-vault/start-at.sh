#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh read       [resource-group] [location]   the vault with the fake key; your account may manage its secrets
#   ./start-at.sh references [resource-group] [location]   the same, and the web app's identity may read the vault
#   ./start-at.sh rotation   [resource-group] [location]   the same, and AI_API_KEY is a Key Vault reference
#
# Needs what setup.sh needs. It writes the names into .env, so the commands of your lab work as they are.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in read|references|rotation) ;; *) echo "usage: ./start-at.sh read|references|rotation [resource-group] [location]" >&2; exit 2 ;; esac
shift
cd "$(dirname "$0")"
./setup.sh "$@"
set -a; source .env; set +a

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$RESOURCE_GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}
SECRET_NAME="ai-api-key"
KEY_VAULT_NAME="$(made Microsoft.KeyVault/vaults kv-sketchcart-)"
if [ -z "$KEY_VAULT_NAME" ]; then
  KEY_VAULT_NAME="kv-sketchcart-$RANDOM$RANDOM"
  az keyvault create --name "$KEY_VAULT_NAME" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" \
    --enable-rbac-authorization true --output none
fi
VAULT_ID="$(az keyvault show --name "$KEY_VAULT_NAME" --query id --output tsv)"
printf 'KEY_VAULT_NAME=%s\nSECRET_NAME=%s\nVAULT_ID=%s\n' "$KEY_VAULT_NAME" "$SECRET_NAME" "$VAULT_ID" >> .env
az role assignment create --role "Key Vault Secrets Officer" \
  --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --scope "$VAULT_ID" --output none

# A new role assignment can take a few minutes to apply, so try again until the secret is stored. A vault that already has the
# secret keeps it: storing it again would add a version, and the rotation lab counts the versions.
for attempt in $(seq 1 18); do
  az keyvault secret show --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --output none 2>/dev/null && break
  az keyvault secret set --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" --value "fake-ai-api-key-0001" \
    --output none 2>/dev/null && break
  [ "$attempt" -lt 18 ] || { echo "The role has not applied yet. Wait a few minutes, then store the secret as the README says." >&2; exit 1; }
  sleep 10
done

if [ "$STAGE" != read ]; then
  PRINCIPAL_ID="$(az webapp identity assign --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" --query principalId --output tsv)"
  echo "PRINCIPAL_ID=$PRINCIPAL_ID" >> .env
  az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
    --settings KEY_VAULT_NAME="$KEY_VAULT_NAME" SECRET_NAME="$SECRET_NAME" --output none
  az role assignment create --role "Key Vault Secrets User" --assignee-object-id "$PRINCIPAL_ID" \
    --assignee-principal-type ServicePrincipal --scope "$VAULT_ID" --output none
fi

if [ "$STAGE" = rotation ]; then
  SECRET_URI="https://$KEY_VAULT_NAME.vault.azure.net/secrets/$SECRET_NAME"
  az webapp config appsettings set --name "$WEB_APP_NAME" --resource-group "$RESOURCE_GROUP" \
    --settings AI_API_KEY="@Microsoft.KeyVault(SecretUri=$SECRET_URI)" MODEL_VERSION="demo-1" --output none
fi

echo "Ready for the lab: $STAGE. Now run: set -a; source .env; set +a"
