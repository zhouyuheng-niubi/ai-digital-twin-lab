#!/usr/bin/env bash
# ============================================================
#  AI+数字孪生平台 — 停止脚本
#  用法: ./scripts/stop.sh
# ============================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PID_FILE="$PROJECT_DIR/.server.pid"
PORT="${APP_PORT:-38765}"

echo "🛑 正在停止 AI+数字孪生平台..."

STOPPED=0

if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        kill "$PID" 2>/dev/null
        for i in $(seq 1 10); do
            if ! kill -0 "$PID" 2>/dev/null; then
                break
            fi
            sleep 0.5
        done
        if kill -0 "$PID" 2>/dev/null; then
            echo "   进程未响应，强制终止..."
            kill -9 "$PID" 2>/dev/null || true
        fi
        echo "   已停止进程 PID: $PID"
        STOPPED=1
    fi
    rm -f "$PID_FILE"
fi

REMAINING=$(lsof -ti:"$PORT" 2>/dev/null || true)
if [ -n "$REMAINING" ]; then
    echo "   清理端口 $PORT 上的残留进程: $REMAINING"
    echo "$REMAINING" | xargs kill 2>/dev/null || true
    sleep 1
    REMAINING=$(lsof -ti:"$PORT" 2>/dev/null || true)
    if [ -n "$REMAINING" ]; then
        echo "$REMAINING" | xargs kill -9 2>/dev/null || true
    fi
    STOPPED=1
fi

if [ "$STOPPED" -eq 1 ]; then
    echo "✅ 平台已停止"
else
    echo "ℹ  平台未在运行"
fi
