#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh version      [resource-group] [location]   the app runs version 1.0
#   ./start-at.sh secrets      [resource-group] [location]   the app runs version 2.0
#   ./start-at.sh modes        [resource-group] [location]   the app reads its secret from Key Vault
#   ./start-at.sh traffic      [resource-group] [location]   multiple revision mode, all traffic on that revision
#   ./start-at.sh scale        [resource-group] [location]   the new revision has all the traffic
#   ./start-at.sh troubleshoot [resource-group] [location]   single revision mode, one replica always running
#
# Needs what setup.sh needs. It writes the names into .env, so the commands of your lab work as they are.
set -euo pipefail

STAGES=(version secrets modes traffic scale troubleshoot)
STAGE="${1:-}"
at=0
for i in "${!STAGES[@]}"; do [ "${STAGES[$i]}" = "$STAGE" ] && at=$((i + 1)); done
[ "$at" -gt 0 ] || { echo "usage: ./start-at.sh version|secrets|modes|traffic|scale|troubleshoot [resource-group] [location]" >&2; exit 2; }
shift
cd "$(dirname "$0")"
./setup.sh "$@"
source .env

APP=(--name sketchcart-web --resource-group "$RESOURCE_GROUP")
latest() { az containerapp show "${APP[@]}" --query properties.latestRevisionName --output tsv; }

# The environment and the app at version 1.0.
# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$RESOURCE_GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}
if [ -z "$(made Microsoft.App/managedEnvironments sketchcart-env)" ]; then
  az containerapp env create --name sketchcart-env --resource-group "$RESOURCE_GROUP" --location "$LOCATION" \
    --enable-workload-profiles --output none
fi
# The labs count revisions, so the app of an earlier run is deleted and made again.
if [ -n "$(made Microsoft.App/containerApps sketchcart-web)" ]; then
  az containerapp delete "${APP[@]}" --yes --output none
fi
sed -e "s|<IDENTITY_ID>|$IDENTITY_ID|g" -e "s|<REGISTRY>|$REGISTRY|g" app.yaml > app.rendered.yaml
az containerapp create "${APP[@]}" --environment sketchcart-env --yaml app.rendered.yaml --output none
FQDN="$(az containerapp show "${APP[@]}" --query properties.configuration.ingress.fqdn --output tsv)"
cat >> .env <<ENV
FQDN=$FQDN
REVISIONS='[].{name:name, active:properties.active, replicas:properties.replicas, traffic:properties.trafficWeight, health:properties.healthState, running:properties.runningState}'
ENV

if [ "$at" -ge 2 ]; then  # version 2.0
  az containerapp update "${APP[@]}" --image "$REGISTRY.azurecr.io/sketchcart-web:2.0" --revision-suffix v2 --output none
fi

if [ "$at" -ge 3 ]; then  # a setting, and a secret that stays in Key Vault
  az containerapp secret set "${APP[@]}" --output none \
    --secrets demo-secret=made-up-value "backend-api-key=keyvaultref:$SECRET_URI,identityref:$IDENTITY_ID"
  az containerapp update "${APP[@]}" --revision-suffix v3kv --output none \
    --set-env-vars APP_MESSAGE="Hello from a setting I changed" APP_SECRET=secretref:backend-api-key
fi

if [ "$at" -ge 4 ]; then  # multiple revision mode, all traffic on the revision that is live now
  az containerapp revision set-mode "${APP[@]}" --mode multiple --output none
  STABLE="$(latest)"
  az containerapp ingress traffic set "${APP[@]}" --revision-weight "$STABLE=100" --output none
  echo "STABLE=$STABLE" >> .env
fi

if [ "$at" -ge 5 ]; then  # the new revision has taken over
  az containerapp update "${APP[@]}" --set-env-vars APP_MESSAGE="Hello from the new revision" --revision-suffix v4 --output none
  az containerapp revision label add "${APP[@]}" --label test --revision "$(latest)" --output none
  az containerapp ingress traffic set "${APP[@]}" --revision-weight latest=100 --output none
  az containerapp revision deactivate "${APP[@]}" --revision "$STABLE" --output none
fi

if [ "$at" -ge 6 ]; then  # the scale rule, one replica always running, single revision mode
  az containerapp update "${APP[@]}" --min-replicas 1 --max-replicas 5 \
    --scale-rule-name http-load --scale-rule-http-concurrency 1 --revision-suffix v6 --output none
  az containerapp revision set-mode "${APP[@]}" --mode single --output none
fi

echo "Ready for the lab: $STAGE. The page: https://$FQDN"
echo "Now run: source .env"
