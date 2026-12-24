#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh server  [resource-group] [location]   the models and an empty server
#   ./start-at.sh rows    [resource-group] [location]   the same, with the documents table and its 15 rows
#   ./start-at.sh vectors [resource-group] [location]   the same, with pgvector and an embedding for each document
#
# Needs what setup.sh needs, and for `rows` and `vectors` the Python environment of the README, activated.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in server|rows|vectors) ;; *) echo "usage: ./start-at.sh server|rows|vectors [resource-group] [location]" >&2; exit 2 ;; esac
shift
GROUP="${1:-rg-demo-ai200-postgres}"
LOCATION="${2:-eastus2}"
cd "$(dirname "$0")"
./setup.sh "$GROUP" "$LOCATION"

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}

ME_ID="$(az ad signed-in-user show --query id --output tsv)"
ME_NAME="$(az ad signed-in-user show --query userPrincipalName --output tsv)"
SERVER="$(made Microsoft.DBforPostgreSQL/flexibleServers pg-sketchcart-)"
if [ -z "$SERVER" ]; then
  SERVER="pg-sketchcart-${RANDOM}${RANDOM}"
  MY_IP="$(curl -s https://api.ipify.org)"  # the only address the firewall will allow
  az postgres flexible-server create \
    --resource-group "$GROUP" --name "$SERVER" --location "$LOCATION" \
    --tier GeneralPurpose --sku-name Standard_D2ds_v4 --storage-size 32 \
    --microsoft-entra-auth Enabled --password-auth Disabled \
    --admin-object-id "$ME_ID" --admin-display-name "$ME_NAME" --admin-type User \
    --public-access "$MY_IP" --yes --output none
else
  echo "Using your server $SERVER. If it refuses the connection, add your current address under Networking in the portal."
fi
cat >> .env <<ENV
GROUP=$GROUP
SERVER=$SERVER
PGHOST=$SERVER.postgres.database.azure.com
PGDATABASE=postgres
PGUSER=$ME_NAME
ENV

if [ "$STAGE" != server ]; then python 02-create-schema.py; fi

if [ "$STAGE" = vectors ]; then
  az postgres flexible-server parameter set --resource-group "$GROUP" --server-name "$SERVER" \
    --name azure.extensions --value vector --output none
  # The new role on the models takes a few minutes to apply: try until the embeddings are in.
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    python 04-pgvector.py && python 05-store-and-search.py && break
    [ "$attempt" = 10 ] && { echo "The embeddings could not be stored: run 04-pgvector.py and 05-store-and-search.py in a few minutes." >&2; exit 1; }
    sleep 30
  done
fi

echo "Ready for the lab: $STAGE. Server: $SERVER. Now run: source .env"
