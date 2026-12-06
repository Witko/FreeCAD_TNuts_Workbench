#!/usr/bin/env bash
# Convenience bash script to run build.py
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "${SCRIPT_DIR}/build.py" "$@"
