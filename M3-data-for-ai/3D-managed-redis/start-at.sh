#!/usr/bin/env bash
# Starts you after the first lab of this section: a cache that you may use, made with the same commands.
#
#   ./start-at.sh cache [resource-group] [location]
#
# Needs what setup.sh needs. It also makes the embedding model (setup.sh), which the last two labs call. Writes .env.
set -euo pipefail

[ "${1:-}" = cache ] || { echo "usage: ./start-at.sh cache [resource-group] [location]" >&2; exit 2; }
shift
GROUP="${1:-rg-demo-ai200-redis}"
LOCATION="${2:-eastus2}"
cd "$(dirname "$0")"
./setup.sh "$GROUP" "$LOCATION"

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

CACHE="$(made Microsoft.Cache/redisEnterprise redis-sketchcart-)"
if [ -z "$CACHE" ]; then
  CACHE="redis-sketchcart-${RANDOM}${RANDOM}"
  az redisenterprise create --name "$CACHE" --resource-group "$GROUP" --location "$LOCATION" \
    --sku Balanced_B3 --clustering-policy EnterpriseCluster --modules name=RediSearch \
    --access-keys-auth Disabled --public-network-access Enabled --output none
fi
az redisenterprise database access-policy-assignment create \
  --resource-group "$GROUP" --cluster-name "$CACHE" --database-name default \
  --access-policy-assignment-name ai200user --access-policy-name default \
  --object-id "$(az ad signed-in-user show --query id --output tsv)" --output none
cat >> .env <<ENV
GROUP=$GROUP
CACHE=$CACHE
REDIS_HOST=$(az redisenterprise show --name "$CACHE" --resource-group "$GROUP" --query hostName --output tsv)
ENV

echo "Ready. Cache: $CACHE. Now run: source .env"
