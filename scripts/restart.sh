#!/usr/bin/env bash
# ============================================================
#  AI+数字孪生平台 — 重启脚本
#  用法: ./scripts/restart.sh
# ============================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "🔄 重启 AI+数字孪生平台..."
echo ""
"$SCRIPT_DIR/stop.sh"
echo ""
sleep 1
"$SCRIPT_DIR/start.sh"
