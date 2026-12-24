#!/usr/bin/env bash
# Starting state for the Azure Functions section: a Service Bus queue and a Key Vault with one secret.
# Usage: ./setup.sh [resource-group] [location]
#   resource-group  default: rg-demo-ai200-functions
#   location        default: eastus2
# Needs the Azure CLI, signed in with `az login`, and openssl.
set -euo pipefail

RESOURCE_GROUP="${1:-rg-demo-ai200-functions}"
LOCATION="${2:-eastus2}"

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$RESOURCE_GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

# The names end in the same six characters; those of an earlier run are used again.
OLD="$(made Microsoft.ServiceBus/namespaces sb-sketchcart-)"
NAME_SUFFIX="${OLD#sb-sketchcart-}"
NAME_SUFFIX="${NAME_SUFFIX:-$(openssl rand -hex 3)}"
SERVICEBUS_NAMESPACE="sb-sketchcart-$NAME_SUFFIX"
QUEUE_NAME="document-jobs"
KEY_VAULT_NAME="kv-sketchcart-$NAME_SUFFIX"
SECRET_NAME="summarizer-api-key"

cd "$(dirname "$0")"
ME="$(az ad signed-in-user show --query id --output tsv)"

echo "Creating resource group $RESOURCE_GROUP in $LOCATION"
az group create --name "$RESOURCE_GROUP" --location "$LOCATION" --output none

echo "Creating Service Bus namespace $SERVICEBUS_NAMESPACE with queue $QUEUE_NAME"
if [ -z "$OLD" ]; then
  az servicebus namespace create --resource-group "$RESOURCE_GROUP" --name "$SERVICEBUS_NAMESPACE" \
    --location "$LOCATION" --output none
fi
az servicebus queue create --resource-group "$RESOURCE_GROUP" --namespace-name "$SERVICEBUS_NAMESPACE" \
  --name "$QUEUE_NAME" --output none
NAMESPACE_ID="$(az servicebus namespace show --resource-group "$RESOURCE_GROUP" --name "$SERVICEBUS_NAMESPACE" \
  --query id --output tsv)"
# So the functions you run on your machine can send and receive as you.
az role assignment create --assignee-object-id "$ME" --assignee-principal-type User \
  --role "Azure Service Bus Data Owner" --scope "$NAMESPACE_ID" --output none

echo "Creating Key Vault $KEY_VAULT_NAME with secret $SECRET_NAME"
if [ -z "$(made Microsoft.KeyVault/vaults "$KEY_VAULT_NAME")" ]; then
  az keyvault create --resource-group "$RESOURCE_GROUP" --name "$KEY_VAULT_NAME" --location "$LOCATION" \
    --enable-rbac-authorization true --output none
fi
VAULT_ID="$(az keyvault show --resource-group "$RESOURCE_GROUP" --name "$KEY_VAULT_NAME" --query id --output tsv)"
az role assignment create --assignee-object-id "$ME" --assignee-principal-type User \
  --role "Key Vault Secrets Officer" --scope "$VAULT_ID" --output none

# A new role assignment can take up to 10 minutes to apply, so try for a while.
# The value is random and written nowhere: the function app only needs to read something.
for attempt in $(seq 1 60); do
  if az keyvault secret set --vault-name "$KEY_VAULT_NAME" --name "$SECRET_NAME" \
       --value "$(openssl rand -hex 16)" --output none 2>/dev/null; then
    break
  fi
  if [ "$attempt" -eq 60 ]; then
    echo "The role assignment has not applied yet. Run this script again in a few minutes." >&2
    exit 1
  fi
  echo "  waiting for the role assignment ($attempt)"
  sleep 10
done

cat > .env <<ENV
RESOURCE_GROUP=$RESOURCE_GROUP
LOCATION=$LOCATION
NAME_SUFFIX=$NAME_SUFFIX
SERVICEBUS_NAMESPACE=$SERVICEBUS_NAMESPACE
QUEUE_NAME=$QUEUE_NAME
KEY_VAULT_NAME=$KEY_VAULT_NAME
SECRET_NAME=$SECRET_NAME
ENV

echo
echo "Made in $RESOURCE_GROUP:"
echo "  Service Bus namespace  $SERVICEBUS_NAMESPACE (queue $QUEUE_NAME)"
echo "  Key Vault              $KEY_VAULT_NAME (secret $SECRET_NAME)"
echo "Wrote .env with these names. Load it in your shell with: set -a; source .env; set +a"
echo
echo "When you are done:"
echo "  az group delete --name $RESOURCE_GROUP --yes --no-wait"
