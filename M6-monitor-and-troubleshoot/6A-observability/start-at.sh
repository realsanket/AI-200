#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh telemetry [resource-group] [location]   both apps running without telemetry, the backend slow
#   ./start-at.sh traces    [resource-group] [location]   the same, with both apps sending telemetry, and ten failed requests
#
# Needs what setup.sh needs. Writes .env.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in telemetry|traces) ;; *) echo "usage: ./start-at.sh telemetry|traces [resource-group] [location]" >&2; exit 2 ;; esac
shift
cd "$(dirname "$0")"
./setup.sh "$@"
source .env

BACKEND_ENV=("BACKEND_MODE=slow")
API_ENV=("BACKEND_URL=http://backend")
if [ "$STAGE" = traces ]; then
  BACKEND_ENV+=("APPLICATIONINSIGHTS_CONNECTION_STRING=$APPLICATIONINSIGHTS_CONNECTION_STRING")
  API_ENV+=("APPLICATIONINSIGHTS_CONNECTION_STRING=$APPLICATIONINSIGHTS_CONNECTION_STRING")
fi

az containerapp create --name backend --resource-group "$RESOURCE_GROUP" --environment "$ENVIRONMENT" \
  --image "$REGISTRY.azurecr.io/backend:1.0" \
  --user-assigned "$IDENTITY_ID" --registry-server "$REGISTRY.azurecr.io" --registry-identity "$IDENTITY_ID" \
  --ingress internal --target-port 8000 --min-replicas 1 --max-replicas 1 \
  --env-vars "${BACKEND_ENV[@]}" --output none
API_FQDN="$(az containerapp create --name api --resource-group "$RESOURCE_GROUP" --environment "$ENVIRONMENT" \
  --image "$REGISTRY.azurecr.io/api:1.0" \
  --user-assigned "$IDENTITY_ID" --registry-server "$REGISTRY.azurecr.io" --registry-identity "$IDENTITY_ID" \
  --ingress external --target-port 8000 --min-replicas 1 --max-replicas 1 \
  --env-vars "${API_ENV[@]}" \
  --query properties.configuration.ingress.fqdn --output tsv)"
echo "API_FQDN=$API_FQDN" >> .env

# A few requests, one after another, so there is something in the logs (they take a few minutes to arrive).
for i in 1 2 3 4 5 6 7 8 9 10; do
  curl --silent --output /dev/null --write-out "%{http_code}\n" --request POST "https://$API_FQDN/process-document" || true
  sleep 1
done

echo "Ready for the lab: $STAGE. Now run: set -a; source .env; set +a"
