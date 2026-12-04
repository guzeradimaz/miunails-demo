#!/usr/bin/env bash
# Deploys public/ to https://guzerchuk.site/demo/miunails/
exec "$(dirname "$0")/../deploy.sh" miunails "$@"
