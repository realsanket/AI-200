#!/usr/bin/env bash
# Starts you in the middle of this section: it makes everything the labs before yours make, with the same commands.
#
#   ./start-at.sh deploy       [resource-group] [location]   the empty cluster, kubectl connected to it
#   ./start-at.sh scale        [resource-group] [location]   version 1.0 with its two Services, no autoscaler
#   ./start-at.sh update       [resource-group] [location]   the same, with its autoscaler
#   ./start-at.sh config       [resource-group] [location]   version 1.0 with its Services and autoscaler, no settings or secret yet
#   ./start-at.sh troubleshoot [resource-group] [location]   the same, with its settings and its secret
#
# Needs what setup.sh needs, and kubectl. The cluster costs money until you delete the group.
set -euo pipefail

STAGE="${1:-}"
case "$STAGE" in deploy|scale|update|config|troubleshoot) ;; *) echo "usage: ./start-at.sh deploy|scale|update|config|troubleshoot [resource-group] [location]" >&2; exit 2 ;; esac
shift
cd "$(dirname "$0")"
./setup.sh "$@"
source .env

# made <type> <start of the name>: the resource an earlier run made in this group, or nothing. It is used again, so that a second
# run does not make a second copy that costs money.
made() {
  az resource list --resource-group "$RESOURCE_GROUP" --resource-type "$1" --query "[?starts_with(name, '$2')].name | [0]" --output tsv 2>/dev/null || true
}
if [ -z "$(made Microsoft.ContainerService/managedClusters aks-sketchcart)" ]; then
  az aks create --resource-group "$RESOURCE_GROUP" --name aks-sketchcart \
    --node-count 2 --generate-ssh-keys --attach-acr "$REGISTRY" --output none
fi
az aks get-credentials --resource-group "$RESOURCE_GROUP" --name aks-sketchcart --overwrite-existing

if [ "$STAGE" != deploy ]; then
  sed "s|<REGISTRY>|$REGISTRY|g" deployment.yaml > deployment.rendered.yaml
  if [ "$STAGE" = scale ]; then
    # An autoscaler left by an earlier run goes first, so that applying the file brings the count back to three pods.
    kubectl delete -f hpa.yaml --ignore-not-found
    kubectl apply -f deployment.rendered.yaml -f service.yaml -f service-internal.yaml
  else
    kubectl apply -f deployment.rendered.yaml -f service.yaml -f service-internal.yaml -f hpa.yaml
  fi
  if [ "$STAGE" = troubleshoot ]; then
    kubectl apply -f configmap.yaml
    kubectl delete secret sketchcart-secret --ignore-not-found
    kubectl create secret generic sketchcart-secret --from-literal=app-secret=made-up-value
    kubectl rollout restart deployment/sketchcart-web
  fi
  kubectl rollout status deployment/sketchcart-web
  # Azure takes a minute or two to give the Service its public address.
  IP=""
  for attempt in $(seq 1 30); do
    IP="$(kubectl get service sketchcart-web --output jsonpath='{.status.loadBalancer.ingress[0].ip}')"
    [ -n "$IP" ] && break
    sleep 10
  done
  [ -n "$IP" ] || { echo "The Service has no public address yet: run kubectl get service sketchcart-web --watch" >&2; exit 1; }
  echo "IP=$IP" >> .env
  echo "The page: http://$IP"
fi

echo "Ready for the lab: $STAGE. Now run: source .env"
