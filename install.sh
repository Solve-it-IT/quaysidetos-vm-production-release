#!/usr/bin/env bash
# ==============================================================================
# Quayside TOS — True 1-Click Customer VM Installer (All-Fixes Edition)
#
# HOW TO USE (1-CLICK):
#   1. Copy this single install.sh file to any new Ubuntu/Debian VM.
#   2. Run:  chmod +x install.sh && sudo ./install.sh
#
# Fixes included:
#   - Sets UID 1001:1001 ownership on /opt/quayside/data (fixes EACCES /data/bucket)
#   - Forces IPv4 & skips apt-get if curl/openssl are already installed
#   - Limits Docker concurrent downloads to 1 & retries pull up to 5x on ISP resets
#   - Preserves existing API_SECRET_KEY if re-run on an existing VM
# ==============================================================================
set -euo pipefail

# ======================== ONE-TIME CONFIG (EDIT ONCE) =========================
GH_OWNER="${GH_OWNER:-solve-it-it}"                               # Your GitHub username/org (lowercase)
GH_TOKEN=""                                  # Blank = installer prompts (never commit a real token)  # Read-only GHCR token (read:packages ONLY)
IMG_NAME="quayside-tos"                          # Docker image name
IMG_TAG="latest"                                 # Docker image tag
APP_DIR="/opt/quayside"                          # Install directory on VM
APP_PORT="8080"                                  # Web UI port
ADMIN_PW=""                                      # Blank = auto-generate strong 15-char password
LIC_URL="${LIC_URL:-https://tos-admin-teal.vercel.app}"      # Your Vercel License & Update Proxy URL
AI_LOCAL="${AI_LOCAL:-}"                            # Blank = installer asks. 1 = enable local AI, 0 = off
AI_MODEL="qwen2.5:1.5b"                           # Small model: qwen2.5:0.5b (~0.5GB RAM) / 1.5b (~1GB) / 3b (~2.5GB, 8GB+ VM)
AI_MEM_LIMIT="2g"                                 # Hard RAM cap for AI container
AI_CPUS="2.0"                                     # Hard CPU cap for AI container
# ==============================================================================

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run as root:  sudo ./install.sh"
  exit 1
fi

echo "============================================================"
echo "   Quayside TOS — 1-Click Secure Commercial VM Installer"
echo "============================================================"

# Only prompt if GH_OWNER or GH_TOKEN were left blank above
if [ -z "$GH_OWNER" ]; then
  read -rp "GitHub username/org (image owner): " GH_OWNER
fi
GH_OWNER="$(echo "$GH_OWNER" | tr '[:upper:]' '[:lower:]' | xargs)"
if [ -z "$GH_OWNER" ]; then
  echo "Error: GH_OWNER is required."
  exit 1
fi

if [ -z "$GH_TOKEN" ]; then
  read -rsp "Read-only GHCR pull token (ghp_... / github_pat_...): " GH_TOKEN
  echo ""
fi
if [ -z "$GH_TOKEN" ]; then
  echo "Error: GH_TOKEN is required."
  exit 1
fi

# Optional lightweight local AI: ask once (default No). AI_LOCAL=1/0 in env skips the prompt.
if [ -z "$AI_LOCAL" ]; then
  if [ -t 0 ]; then
    read -rp "Install lightweight local AI assistant? Small model ${AI_MODEL}, ~1GB download, ~1GB RAM only while answering, capped ${AI_MEM_LIMIT}/${AI_CPUS} CPU. [y/N]: " AI_ANS || AI_ANS=""
    case "$AI_ANS" in y|Y|yes|YES) AI_LOCAL="1";; *) AI_LOCAL="0";; esac
  else
    AI_LOCAL="0"
  fi
fi

AUTO_PW=0
if [ -z "$ADMIN_PW" ]; then
  ADMIN_PW="QS-$(openssl rand -base64 12 2>/dev/null | tr -dc 'A-Za-z0-9' | head -c 12 || echo 'Admin2026Port')!"
  AUTO_PW=1
fi

IMAGE_FULL="ghcr.io/${GH_OWNER}/${IMG_NAME}:${IMG_TAG}"

echo ""
echo "[1/6] Checking system requirements (curl, openssl, ca-certificates)..."
if ! command -v curl >/dev/null 2>&1 || ! command -v openssl >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get -o Acquire::ForceIPv4=true update -qq || true
    apt-get -o Acquire::ForceIPv4=true install -y -qq curl openssl ca-certificates >/dev/null || true
  elif command -v dnf >/dev/null 2>&1; then
    dnf install -y -q curl openssl ca-certificates >/dev/null || true
  elif command -v yum >/dev/null 2>&1; then
    yum install -y -q curl openssl ca-certificates >/dev/null || true
  fi
else
  echo "  Already installed (skipping apt-get)."
fi

echo "[2/6] Checking Docker & Docker Compose..."
if ! command -v docker >/dev/null 2>&1; then
  curl -4fsSL https://get.docker.com | sh
  systemctl enable --now docker >/dev/null 2>&1 || true
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Error: Docker Compose plugin is missing."
  exit 1
fi

# Prevent ISP TCP resets during multi-layer pulls (1 layer at a time)
if [ ! -f /etc/docker/daemon.json ]; then
  mkdir -p /etc/docker
  echo '{"max-concurrent-downloads": 1}' > /etc/docker/daemon.json
  systemctl restart docker >/dev/null 2>&1 || true
  sleep 2
fi

echo "[3/6] Creating ${APP_DIR}, .env, docker-compose.yml & update-vm.sh..."
mkdir -p "${APP_DIR}/data" "${APP_DIR}/scripts"
# Match non-root container user 'quayside' (UID/GID 1001) so SQLite & /data/bucket work cleanly
chown -R 1001:1001 "${APP_DIR}/data"

if [ ! -f /etc/machine-id ]; then
  if command -v systemd-machine-id-setup >/dev/null 2>&1; then
    systemd-machine-id-setup
  else
    openssl rand -hex 16 > /etc/machine-id
  fi
fi

# Preserve existing API_SECRET_KEY if re-running on an existing VM
EXISTING_KEY=""
if [ -f "${APP_DIR}/.env" ]; then
  EXISTING_KEY=$(grep '^API_SECRET_KEY=' "${APP_DIR}/.env" | cut -d= -f2- || true)
fi
API_SECRET_KEY="${EXISTING_KEY:-$(openssl rand -hex 32)}"

cat <<EOF > "${APP_DIR}/.env"
API_SECRET_KEY=${API_SECRET_KEY}
BOOTSTRAP_ADMIN_PASSWORD=${ADMIN_PW}
LICENSE_SERVER_URL=${LIC_URL}
AI_LOCAL=${AI_LOCAL}
AI_ENABLED=$([ "$AI_LOCAL" = "1" ] && echo true || echo false)
AI_PROVIDER=openai-compatible
AI_MODEL=${AI_MODEL}
AI_BASE_URL=http://ollama:11434/v1
AI_ALLOW_LAN=$([ "$AI_LOCAL" = "1" ] && echo true || echo false)
AI_MEM_LIMIT=${AI_MEM_LIMIT}
AI_CPUS=${AI_CPUS}
EOF
chmod 600 "${APP_DIR}/.env"

cat <<EOF > "${APP_DIR}/docker-compose.yml"
services:
  quayside:
    image: ${IMAGE_FULL}
    container_name: quayside-tos
    restart: unless-stopped
    ports:
      - "${APP_PORT}:8080"
    environment:
      - PORT=8080
      - DATA_DIR=/data
      - ALLOW_HTTP_COOKIES=true
      - BACKUP_CRON_HOUR=1
      - API_SECRET_KEY=\${API_SECRET_KEY}
      - BOOTSTRAP_ADMIN_PASSWORD=\${BOOTSTRAP_ADMIN_PASSWORD}
      - LICENSE_SERVER_URL=\${LICENSE_SERVER_URL:-https://tos-admin-teal.vercel.app}
      # Optional local AI (off by default). Set AI_LOCAL=1 in .env to enable.
      - AI_ENABLED=\${AI_ENABLED:-}
      - AI_PROVIDER=\${AI_PROVIDER:-}
      - AI_MODEL=\${AI_MODEL:-}
      - AI_BASE_URL=\${AI_BASE_URL:-}
      - AI_ALLOW_LAN=\${AI_ALLOW_LAN:-}
      - AI_API_KEY=\${AI_API_KEY:-}
    volumes:
      - ./data:/data
      - /etc/machine-id:/etc/machine-id:ro
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://127.0.0.1:8080/healthz"]
      interval: 15s
      timeout: 5s
      retries: 3

  # Optional local AI sidecar — NOT started unless profile is enabled:
  #   docker compose --profile ai up -d
  # Small model, RAM/CPU capped, unloads after 5 min idle, internal only (no port).
  ollama:
    image: ollama/ollama:latest
    container_name: quayside-ai
    restart: unless-stopped
    profiles: ["ai"]
    environment:
      - OLLAMA_KEEP_ALIVE=5m
      - OLLAMA_NUM_PARALLEL=1
      - OLLAMA_MAX_LOADED_MODELS=1
    volumes:
      - ./ai-models:/root/.ollama
    mem_limit: \${AI_MEM_LIMIT:-2g}
    cpus: \${AI_CPUS:-2.0}
EOF

cat <<'EOF' > "${APP_DIR}/scripts/update-vm.sh"
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
SERVICE="quayside"
mkdir -p ./data/pre-upgrade-backups
chown -R 1001:1001 ./data

echo "[1/5] Recording current image for rollback..."
PREV_IMAGE=$(docker inspect --format='{{.Image}}' quayside-tos 2>/dev/null || true)

echo "[2/5] Pre-pulling new Docker image while live (with auto-retry)..."
PULL_OK=0
for attempt in 1 2 3 4 5; do
  if docker compose pull "$SERVICE"; then
    PULL_OK=1
    break
  fi
  echo "  Pull interrupted (attempt $attempt/5) — retrying in 5s..."
  sleep 5
done
if [ "$PULL_OK" -ne 1 ]; then
  echo "ERROR: Could not pull new image after 5 attempts."
  exit 1
fi

echo "[3/5] Taking live-safe SQLite backup..."
STAMP=$(date +%Y%m%d-%H%M%S)
if [ -f "./data/quayside.db" ]; then
  docker exec quayside-tos sqlite3 /data/quayside.db ".backup '/data/pre-upgrade-backups/quayside-${STAMP}.db'" 2>/dev/null || \
    cp "./data/quayside.db" "./data/pre-upgrade-backups/quayside-${STAMP}.db"
fi

echo "[4/5] Fast cutover (~2-3s)..."
docker compose up -d --no-deps "$SERVICE"

echo "[5/5] Verifying health..."
for i in $(seq 1 20); do
  if docker exec quayside-tos curl -fsS http://127.0.0.1:8080/healthz >/dev/null 2>&1; then
    echo "SUCCESS: Quayside TOS upgraded and healthy!"
    exit 0
  fi
  sleep 1
done

echo "ERROR: Health check failed! Auto-rolling back..."
if [ -n "$PREV_IMAGE" ]; then
  docker tag "$PREV_IMAGE" "$(docker compose config | awk '/image:/{print $2; exit}')"
  docker compose up -d --no-deps "$SERVICE"
  echo "ROLLBACK COMPLETE."
fi
exit 1
EOF
chmod +x "${APP_DIR}/scripts/update-vm.sh"

echo "[4/6] Logging in to private GitHub Container Registry (ghcr.io)..."
echo "${GH_TOKEN}" | docker login ghcr.io -u "${GH_OWNER}" --password-stdin

echo "[5/6] Downloading compiled Quayside TOS image & starting container..."
cd "${APP_DIR}"
PULL_OK=0
for attempt in 1 2 3 4 5; do
  if docker compose pull; then
    PULL_OK=1
    break
  fi
  echo "  Network reset during pull (attempt $attempt/5) — resuming in 5s..."
  sleep 5
done
if [ "$PULL_OK" -ne 1 ]; then
  echo "Error: Failed to pull image after 5 attempts. Check network/ISP connection."
  exit 1
fi

chown -R 1001:1001 "${APP_DIR}/data"
if [ "$AI_LOCAL" = "1" ]; then
  RAM_GB=$(awk '/MemTotal/{printf "%d", $2/1024/1024}' /proc/meminfo 2>/dev/null || echo 0)
  echo "Local AI enabled: model=${AI_MODEL} mem_limit=${AI_MEM_LIMIT} cpus=${AI_CPUS} (VM RAM ~${RAM_GB}GB)"
  if [ "$RAM_GB" -gt 0 ] && [ "$RAM_GB" -lt 4 ]; then
    echo "WARNING: VM RAM under 4GB — use qwen2.5:0.5b or disable AI_LOCAL. TOS itself is unaffected."
  fi
  mkdir -p "${APP_DIR}/ai-models"
  docker compose --profile ai up -d
  echo "Downloading small AI model ${AI_MODEL} (one time, ~1GB for 1.5b)..."
  for i in $(seq 1 30); do
    if docker exec quayside-ai ollama list >/dev/null 2>&1; then break; fi
    sleep 2
  done
  docker exec quayside-ai ollama pull "${AI_MODEL}" || echo "WARNING: model pull failed (network?). Retry later: docker exec quayside-ai ollama pull ${AI_MODEL}"
else
  docker compose up -d
fi

echo "[6/6] Verifying server health..."
OK=0
for i in $(seq 1 25); do
  if curl -fsS "http://127.0.0.1:${APP_PORT}/healthz" >/dev/null 2>&1; then
    OK=1
    break
  fi
  sleep 1
done

VM_IP=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "localhost")
echo ""
echo "============================================================"
if [ "$OK" -eq 1 ]; then
  echo "  INSTALL COMPLETE — Quayside TOS is LIVE!"
else
  echo "  WARNING: Container started, still warming up. Check: docker logs quayside-tos"
fi
echo "  Web URL:        http://${VM_IP}:${APP_PORT}"
echo "  Admin Username: admin"
if [ "$AUTO_PW" -eq 1 ]; then
  echo "  Admin Password: ${ADMIN_PW}   <-- SAVE THIS NOW"
else
  echo "  Admin Password: (configured in install.sh)"
fi
echo "  License Proxy:  ${LIC_URL}"
echo "  Data Folder:    ${APP_DIR}/data"
echo "============================================================"
