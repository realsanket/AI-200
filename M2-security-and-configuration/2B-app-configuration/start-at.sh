#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh labels   [resource-group] [location]   the store with its two settings; your account may change them
#   ./start-at.sh keyvault [resource-group] [location]   the same, with the settings of each environment
#   ./start-at.sh flags    [resource-group] [location]   the same state as keyvault, for the sentinel lab
#   ./start-at.sh rollout  [resource-group] [location]   the same, and the flag AIEnabled is on, the sentinel is 2 and
#                                                        Production shows 8 results
#
# Needs what setup.sh needs. It writes the names into .env, so the commands of your lab work as they are.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in labels|keyvault|flags|rollout) ;; *) echo "usage: ./start-at.sh labels|keyvault|flags|rollout [resource-group] [location]" >&2; exit 2 ;; esac
shift
cd "$(dirname "$0")"
./setup.sh "$@"
set -a; source .env; set +a

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$RESOURCE_GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}
APPCONFIG_NAME="$(made Microsoft.AppConfiguration/configurationStores appcs-sketchcart-)"
if [ -z "$APPCONFIG_NAME" ]; then
  APPCONFIG_NAME="appcs-sketchcart-$RANDOM$RANDOM"
  az appconfig create --name "$APPCONFIG_NAME" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" --sku Free --output none
fi
STORE_ID="$(az appconfig show --name "$APPCONFIG_NAME" --resource-group "$RESOURCE_GROUP" --query id --output tsv)"
ENDPOINT="$(az appconfig show --name "$APPCONFIG_NAME" --resource-group "$RESOURCE_GROUP" --query endpoint --output tsv)"
printf 'APPCONFIG_NAME=%s\nSTORE_ID=%s\nAZURE_APPCONFIG_ENDPOINT=%s\nAPP_ENV=Production\n' "$APPCONFIG_NAME" "$STORE_ID" "$ENDPOINT" >> .env
az role assignment create --role "App Configuration Data Owner" \
  --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User --scope "$STORE_ID" --output none

setting() { az appconfig kv set --name "$APPCONFIG_NAME" --auth-mode login --yes --output none "$@"; }

# A new role assignment can take up to 15 minutes to apply, so try again until the first setting is stored.
for attempt in $(seq 1 45); do
  setting --key "Assistant:MaxResults" --value 3 2>/dev/null && break
  [ "$attempt" -lt 45 ] || { echo "The role has not applied yet. Wait a few minutes, then add the settings as the README says." >&2; exit 1; }
  sleep 20
done
setting --key "Assistant:ResponseStyle" --value concise

if [ "$STAGE" != labels ]; then
  setting --key "Assistant:MaxResults" --value 5 --label Production
  setting --key "Assistant:ResponseStyle" --value detailed --label Development
  setting --key "Assistant:Backend" --label Development --content-type "application/json" \
    --value '{"endpoint":"https://api-dev.sketchcart.example","timeoutSeconds":30}'
  setting --key "Assistant:Backend" --label Production --content-type "application/json" \
    --value '{"endpoint":"https://api.sketchcart.example","timeoutSeconds":10}'
  setting --key "Assistant:Regions" --content-type "application/json" --value '["eastus2","westeurope"]'
fi

if [ "$STAGE" = rollout ]; then
  setting --key "Assistant:MaxResults" --value 8 --label Production
  az appconfig feature set --name "$APPCONFIG_NAME" --auth-mode login --yes --feature AIEnabled --output none
  az appconfig feature enable --name "$APPCONFIG_NAME" --auth-mode login --yes --feature AIEnabled --output none
  setting --key "Assistant:Sentinel" --value 2  # last: a running app reloads its settings when this changes
fi

echo "Ready for the lab: $STAGE. Now run: set -a; source .env; set +a"
