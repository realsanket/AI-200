#!/usr/bin/env bash
# Makes what this section starts from: the registry with sketchcart-web:1.0 and 1.1, and the app's identity with
# AcrPull, as Azure Container Registry's section and App Service's section leave them. It takes your .env from those
# sections when the registry still exists, and makes only what is missing, so it is the same command whether you
# continue, skip ahead or come back after deleting everything. It makes no web app: ./start-at.sh webapp does.
#
# Usage: ./setup.sh [resource-group] [location]
#   resource-group  default: the one that holds your registry, or rg-demo-ai200-m1-acr
#   location        default eastus2, used only when the resource group does not exist yet
# Needs: the Azure CLI, signed in (`az login`).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"

"$HERE/../1C-app-service/setup.sh" "$@"
cp "$HERE/../1C-app-service/.env" "$HERE/.env"

echo "Copied .env to this folder. In a terminal here: source .env"
