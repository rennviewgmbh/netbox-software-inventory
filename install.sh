#!/usr/bin/env bash
# NetBox Software Inventory - installer
#
#   ./install.sh build  [netbox-docker dir]   build the NetBox image with the plugins and wire it into netbox-docker
#   ./install.sh plugin [netbox dir]          install the plugins into a bare-metal NetBox (venv) instead
#   ./install.sh setup                        create the data model + catalog + bulk script through the REST API
#   ./install.sh verify                       run the post-install checks (REST API, cleans up after itself)
#
# setup/verify need:  NETBOX_URL=http://netbox:8080  and  NETBOX_TOKEN=<token>  (or NETBOX_TOKEN_FILE=<file>)
# optional:           NETBOX_DOCKER_DIR=/path/to/netbox-docker  (lets setup restart NetBox after schema changes)
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${IMAGE:-netbox-software-inventory:latest}"
NETBOX_IMAGE="${NETBOX_IMAGE:-docker.io/netboxcommunity/netbox:v4.7-5.1.2}"
PY="${PYTHON:-python3}"

say()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

compose() {
  if docker compose version >/dev/null 2>&1; then docker compose "$@";
  elif command -v docker-compose >/dev/null; then docker-compose "$@";
  else die "docker compose not found"; fi
}

need_api() {
  [[ -n "${NETBOX_URL:-}" ]] || die "set NETBOX_URL, e.g. export NETBOX_URL=http://netbox.example.com:8080"
  [[ -n "${NETBOX_TOKEN:-}${NETBOX_TOKEN_FILE:-}" ]] || die "set NETBOX_TOKEN (or NETBOX_TOKEN_FILE) to an API token with write access"
  command -v "$PY" >/dev/null || die "python3 is required"
}

cmd_build() {
  local nbd="${1:-}"
  command -v docker >/dev/null || die "docker is required"
  say "Building $IMAGE from $NETBOX_IMAGE"
  docker build --build-arg NETBOX_IMAGE="$NETBOX_IMAGE" -t "$IMAGE" -f "$REPO/docker/Dockerfile" "$REPO"
  if [[ -z "$nbd" ]]; then
    say "Image built. Point your NetBox web and worker services at image: $IMAGE and add the plugins (see docker/configuration/plugins.py)."
    return
  fi
  [[ -f "$nbd/docker-compose.yml" ]] || die "$nbd does not look like a netbox-docker checkout (no docker-compose.yml)"
  if [[ -e "$nbd/docker-compose.override.yml" ]] && ! grep -q "$IMAGE" "$nbd/docker-compose.override.yml"; then
    die "$nbd/docker-compose.override.yml exists already - add 'image: $IMAGE' to the netbox and netbox-worker services yourself"
  fi
  if [[ -f "$nbd/configuration/plugins.py" ]] && grep -q 'netbox_software_ui' "$nbd/configuration/plugins.py"; then
    say "plugins.py already lists the plugins"
  else
    [[ -f "$nbd/configuration/plugins.py" ]] && cp "$nbd/configuration/plugins.py" "$nbd/configuration/plugins.py.bak.$(date +%s)"
    cp "$REPO/docker/configuration/plugins.py" "$nbd/configuration/plugins.py"
    say "Wrote $nbd/configuration/plugins.py (backup kept if one existed)"
  fi
  cat > "$nbd/docker-compose.override.yml" <<EOF
# Added by netbox-software-inventory/install.sh
services:
  netbox:
    image: $IMAGE
    pull_policy: never
    healthcheck:
      start_period: 600s   # first start runs all database migrations
  netbox-worker:
    image: $IMAGE
    pull_policy: never
EOF
  say "Restarting NetBox (database migrations for the plugins run on start)"
  (cd "$nbd" && compose up -d)
  say "Done. When NetBox is healthy, run: ./install.sh setup"
}

cmd_plugin() {
  local nb="${1:-/opt/netbox}"
  [[ -x "$nb/venv/bin/python" ]] || die "no NetBox venv at $nb/venv"
  say "Installing plugins into $nb/venv"
  "$nb/venv/bin/pip" install -r "$REPO/docker/plugin_requirements.txt" "$REPO/plugin/netbox-software-ui"
  grep -qs '^netboxlabs-netbox-custom-objects' "$nb/local_requirements.txt" || cat "$REPO/docker/plugin_requirements.txt" | grep -v '^#' >> "$nb/local_requirements.txt"
  cat <<EOF

Next steps (as described in docs/INSTALL.md):
  1. In $nb/netbox/netbox/configuration.py set:
       PLUGINS = ["netbox_custom_objects", "netbox_software_ui"]
  2. cd $nb/netbox && ../venv/bin/python manage.py migrate && ../venv/bin/python manage.py collectstatic --no-input
  3. sudo systemctl restart netbox netbox-rq
  4. ./install.sh setup
Note: netbox_software_ui is installed from this checkout; add it to local_requirements.txt
(by path) if you want NetBox's upgrade.sh to keep it.
EOF
}

cmd_setup() {
  need_api
  say "Waiting for the NetBox API at $NETBOX_URL"
  for i in $(seq 1 60); do
    "$PY" -c "import sys; sys.path.insert(0, '$REPO/setup'); from netbox_client import api; api('GET', '/status/')" 2>/dev/null && break
    [[ $i == 60 ]] && die "NetBox API not reachable or token rejected: $NETBOX_URL"
    sleep 5
  done
  say "Creating the software inventory data model"
  out=$("$PY" "$REPO/setup/setup_schema.py") || die "schema setup failed"
  echo "$out"
  if grep -q '^IMPORTANT: the schema changed' <<<"$out"; then
    # custom-objects caches its models per worker process: restart before loading data
    if [[ -n "${NETBOX_DOCKER_DIR:-}" ]]; then
      say "Restarting NetBox (web + worker) so all workers load the new fields"
      (cd "$NETBOX_DOCKER_DIR" && compose restart netbox netbox-worker >/dev/null)
      for i in $(seq 1 60); do
        "$PY" -c "import sys; sys.path.insert(0, '$REPO/setup'); from netbox_client import api; api('GET', '/status/')" 2>/dev/null && break
        sleep 5
      done
    else
      die "Restart NetBox now (web + worker; e.g. 'docker compose restart netbox netbox-worker'), then run ./install.sh setup again. Set NETBOX_DOCKER_DIR to let the installer do it."
    fi
  fi
  if [[ "${SKIP_CATALOG:-0}" != "1" ]]; then
    say "Loading the starter catalog (SKIP_CATALOG=1 to skip)"
    "$PY" "$REPO/setup/load_catalog.py" "${CATALOG:-$REPO/setup/catalog.json}"
  fi
  say "Uploading the bulk 'Add software' script"
  "$PY" "$REPO/setup/deploy_script.py" || say "Script upload failed (optional feature) - see docs/TROUBLESHOOTING.md"
  say "Setup complete. Run ./install.sh verify to test."
}

cmd_verify() { need_api; "$PY" "$REPO/tests/verify_install.py"; }

case "${1:-}" in
  build)  shift; cmd_build "$@" ;;
  plugin) shift; cmd_plugin "$@" ;;
  setup)  cmd_setup ;;
  verify) cmd_verify ;;
  all)    shift; cmd_build "$@"; cmd_setup; cmd_verify ;;
  *) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
