#!/usr/bin/env bash
# One-command setup + run for GitHub Codespaces.
set -e
cd "$(dirname "$0")"

if [ -z "$CODESPACE_NAME" ]; then
  echo "This script is for GitHub Codespaces."; exit 1
fi
DOM="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
FRONT="https://${CODESPACE_NAME}-3000.${DOM}"
API="https://${CODESPACE_NAME}-8000.${DOM}"

if [ ! -f .env ]; then
  printf "Paste your OpenAI API key (starts with sk-) and press Enter: "
  read -r KEY
  cat > .env <<ENVEOF
POSTGRES_PASSWORD=$(openssl rand -hex 16)
AUTH_SECRET=$(openssl rand -hex 32)
OPENAI_API_KEY=$KEY
OPENAI_MODEL=gpt-4o-mini
OPENAI_ALLOWED_MODELS=gpt-4o-mini,gpt-4o,gpt-4.1-mini
ENVIRONMENT=development
COOKIE_SECURE=true
COOKIE_SAMESITE=none
FRONTEND_URLS=$FRONT
NEXT_PUBLIC_API_URL=$API
NEXT_PUBLIC_SITE_URL=$FRONT
NEXT_PUBLIC_CONTACT_EMAIL=support@example.com
NEXT_PUBLIC_OPERATOR_NAME=Persona
ENVEOF
  echo ".env created."
fi

# Make ports reachable from the browser (needed for frontend -> API calls)
(gh codespace ports visibility 3000:public 8000:public -c "$CODESPACE_NAME" 2>/dev/null) \
  || echo "Note: if the app can't reach the API, set ports 3000 and 8000 to Public in the Ports tab."

docker compose up --build -d
echo "Waiting for the backend..."
sleep 15
docker compose exec -T backend python seed.py || true
echo ""
echo "DONE. Open: $FRONT"
