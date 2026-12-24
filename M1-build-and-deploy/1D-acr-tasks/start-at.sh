#!/usr/bin/env bash
# For the lab "Deploy an automatically built image to Azure App Service": runs setup.sh, then makes the web app of
# App Service's section again if you deleted it. A web app that is still there is left as it is.
#
# Usage: ./start-at.sh webapp [resource-group] [location]
# Needs: the Azure CLI, signed in (`az login`). The App Service plan bills while it exists.
set -euo pipefail

case "${1:-}" in
  webapp) shift ;;
  *) echo "Usage: ./start-at.sh webapp [resource-group] [location]" >&2; exit 2 ;;
esac
cd "$(dirname "$0")"
APP_SERVICE=../1C-app-service

# Writes one line of the App Service folder's .env and keeps the other lines.    save <name> <value>
save() {
  local rest
  rest=$(grep -v "^$1=" "$APP_SERVICE/.env" || true)
  { if [ -n "$rest" ]; then printf '%s\n' "$rest"; fi; printf '%s=%s\n' "$1" "$2"; } > "$APP_SERVICE/.env"
}

./setup.sh "$@"
unset PLAN APP HOST
source .env

APP="${APP:-}"
if [ -z "$APP" ]; then
  APP=$(az webapp list --resource-group "$RESOURCE_GROUP" --query "[0].name" --output tsv)
fi
PORT=""
if [ -n "$APP" ]; then
  PORT=$(az webapp config appsettings list --resource-group "$RESOURCE_GROUP" --name "$APP" \
    --query "[?name=='WEBSITES_PORT'] | [0].value" --output tsv)
fi

if [ "$PORT" = 8000 ]; then
  echo "The web app $APP is there: it is left as it is."
  PLAN_ID=$(az webapp show --resource-group "$RESOURCE_GROUP" --name "$APP" --query appServicePlanId --output tsv)
  HOST=$(az webapp show --resource-group "$RESOURCE_GROUP" --name "$APP" --query defaultHostName --output tsv)
  save PLAN "${PLAN_ID##*/}"
  save APP "$APP"
  save HOST "$HOST"
else
  # The web app with image 1.1, then what the settings and health check labs set on it.
  "$APP_SERVICE/start-at.sh" settings "$@"
  unset APP HOST
  source "$APP_SERVICE/.env"
  az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP" \
    --settings APP_MESSAGE="Hello from App Service" APP_SECRET="made-up-value" --output none
  az webapp config set --resource-group "$RESOURCE_GROUP" --name "$APP" \
    --generic-configurations '{"healthCheckPath": "/health"}' --output none
fi
cp "$APP_SERVICE/.env" .env

echo "Ready for the lab: webapp"
echo "App:            https://$HOST"
echo "In a terminal here: source .env"
