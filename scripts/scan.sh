#!/usr/bin/env bash
# Optional code-quality / security scanning. Each scanner is gated by its own
# switch in .env (SONARQUBE_ENABLED, SNYK_ENABLED); disabled scanners are
# skipped with exit 0 so `make scan` is always safe to run.
#
#   scripts/scan.sh sonar | snyk | all
set -euo pipefail
cd "$(dirname "$0")/.."

# Load .env without overriding variables already set in the shell/CI,
# so one-off overrides work: SNYK_ENABLED=true make snyk
if [[ -f .env ]]; then
  while IFS= read -r line; do
    [[ "$line" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]] || continue
    key="${line%%=*}"
    [[ -n "${!key+x}" ]] && continue
    eval "export $line"
  done < .env
fi

on() { [[ "${1:-false}" =~ ^(true|1|yes|on)$ ]]; }

run_sonar() {
  if ! on "${SONARQUBE_ENABLED:-false}"; then
    echo "• SonarQube: disabled (set SONARQUBE_ENABLED=true in .env)"; return 0
  fi
  : "${SONAR_TOKEN:?SONARQUBE_ENABLED=true but SONAR_TOKEN is empty}"
  echo "• SonarQube: running tests with coverage…"
  uv run pytest -q --cov --cov-report=xml:coverage.xml >/dev/null

  local host="${SONAR_HOST_URL:-http://localhost:9000}" net_args=()
  # Self-hosted SonarQube from the `quality` compose profile: reach it by service name.
  if [[ "$host" =~ localhost|127\.0\.0\.1 ]]; then
    host="http://sonarqube:9000"; net_args=(--network zeus_quality)
  fi
  local extra=()
  [[ -n "${SONAR_ORGANIZATION:-}" ]] && extra+=("-Dsonar.organization=${SONAR_ORGANIZATION}")

  echo "• SonarQube: scanning → ${SONAR_HOST_URL}"
  docker run --rm "${net_args[@]}" \
    -e SONAR_HOST_URL="$host" -e SONAR_TOKEN \
    -v "$PWD:/usr/src" \
    sonarsource/sonar-scanner-cli:latest \
    -Dsonar.projectKey="${SONAR_PROJECT_KEY:-zeus}" "${extra[@]}"
}

run_snyk() {
  if ! on "${SNYK_ENABLED:-false}"; then
    echo "• Snyk: disabled (set SNYK_ENABLED=true in .env)"; return 0
  fi
  : "${SNYK_TOKEN:?SNYK_ENABLED=true but SNYK_TOKEN is empty}"
  local snyk=(npx --yes snyk@latest) common=(--severity-threshold="${SNYK_SEVERITY_THRESHOLD:-high}")
  [[ -n "${SNYK_ORG:-}" ]] && common+=(--org="$SNYK_ORG")
  local rc=0 tmp
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' RETURN

  echo "• Snyk: Python dependencies (uv.lock → requirements)…"
  uv sync --all-packages --frozen -q
  uv export --frozen --all-packages --no-hashes --no-emit-workspace \
    --format requirements-txt -o "$tmp/requirements.txt" -q
  "${snyk[@]}" test --file="$tmp/requirements.txt" --package-manager=pip \
    --command="$PWD/.venv/bin/python" --skip-unresolved --project-name=zeus-python \
    "${common[@]}" || rc=1

  echo "• Snyk: frontend dependencies (pnpm)…"
  "${snyk[@]}" test --file=apps/frontend/pnpm-lock.yaml --project-name=zeus-frontend \
    "${common[@]}" || rc=1

  echo "• Snyk: code (SAST)…"
  "${snyk[@]}" code test "${common[@]}" || rc=1

  if on "${SNYK_SCAN_CONTAINERS:-false}"; then
    for img in $(docker image ls --format '{{.Repository}}:{{.Tag}}' | grep '^zeus/'); do
      echo "• Snyk: container $img…"
      "${snyk[@]}" container test "$img" "${common[@]}" || rc=1
    done
  fi
  return $rc
}

case "${1:-all}" in
  sonar) run_sonar ;;
  snyk)  run_snyk ;;
  all)   rc=0; run_sonar || rc=1; run_snyk || rc=1; exit $rc ;;
  *) echo "usage: $0 sonar|snyk|all" >&2; exit 2 ;;
esac
