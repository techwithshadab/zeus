#!/usr/bin/env bash
# Create .env from .env.example, filling generated secrets. Never overwrites .env.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f .env ]]; then
  echo ".env already exists — leaving it untouched. Delete it first to regenerate." >&2
  exit 0
fi

rand()   { openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c 40; }
hex64()  { openssl rand -hex 32; }
uuid()   { python3 -c 'import uuid;print(uuid.uuid4())'; }

out=""
while IFS= read -r line || [[ -n "$line" ]]; do
  case "$line" in
    *=__GENERATE_HEX64__) line="${line%=*}=$(hex64)";;
    *=__GENERATE_PK__)    line="${line%=*}=pk-lf-$(uuid)";;
    *=__GENERATE_SK__)    line="${line%=*}=sk-lf-$(uuid)";;
    *=__GENERATE__)       line="${line%=*}=$(rand)";;
  esac
  out+="$line"$'\n'
done < .env.example

umask 077
printf '%s' "$out" > .env
echo "Created .env (mode 600). Now fill in: CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY, TAVILY_API_KEY, SOCRATA_APP_TOKEN."
