#!/usr/bin/env bash
# ==============================================================================
# Automated Property Engine v3.0 - Headless Linux Production Runner
# ==============================================================================

set -euo pipefail

# Directory Setup
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOG_DIR="${PROJECT_DIR}/logs"
LOCK_FILE="/tmp/property_engine.lock"
LOG_FILE="${LOG_DIR}/engine.log"

mkdir -p "${LOG_DIR}"

# 1. Lockfile Check (Prevent overlapping cron runs)
exec 200>"${LOCK_FILE}"
if ! flock -n 200; then
    echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] Another instance of Property Engine is already running. Exiting." >> "${LOG_FILE}"
    exit 0
fi

echo "==========================================================" >> "${LOG_FILE}"
echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] STARTING HEADLESS PROPERTY ENGINE RUN" >> "${LOG_FILE}"
echo "==========================================================" >> "${LOG_FILE}"

# 2. Execute Python Pipeline with Virtual Environment
cd "${PROJECT_DIR}"
PYTHONPATH=. ./venv/bin/python3 -m src.main >> "${LOG_FILE}" 2>&1

echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] RUN COMPLETE" >> "${LOG_FILE}"
