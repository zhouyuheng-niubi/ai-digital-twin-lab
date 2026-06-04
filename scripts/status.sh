#!/usr/bin/env bash
# ============================================================
#  AI+数字孪生平台 — 状态查看脚本
#  用法: ./scripts/status.sh
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PID_FILE="$PROJECT_DIR/.server.pid"
PORT="${APP_PORT:-38765}"
LOG_FILE="$PROJECT_DIR/logs/server.log"

echo "📊 AI+数字孪生平台运行状态"
echo "════════════════════════════════════════"

if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        UPTIME=$(ps -o etime= -p "$PID" 2>/dev/null | tr -d ' ')
        MEM=$(ps -o rss= -p "$PID" 2>/dev/null | awk '{printf "%.1f MB", $1/1024}')
        echo "状态:   🟢 运行中"
        echo "PID:    $PID"
        echo "运行时间: $UPTIME"
        echo "内存:   $MEM"
    else
        echo "状态:   🔴 已停止（PID文件残留）"
        rm -f "$PID_FILE"
    fi
else
    RUNNING=$(lsof -ti:"$PORT" 2>/dev/null || true)
    if [ -n "$RUNNING" ]; then
        echo "状态:   🟡 端口 $PORT 被占用 (PID: $RUNNING)"
    else
        echo "状态:   🔴 未运行"
    fi
fi

echo "端口:   $PORT"

LOCAL_IP=$(python3 -c "
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(('8.8.8.8', 80))
    print(s.getsockname()[0])
except Exception:
    print('127.0.0.1')
finally:
    s.close()
" 2>/dev/null)
echo "局域网: http://$LOCAL_IP:$PORT"

if [ -f "$LOG_FILE" ]; then
    SIZE=$(du -h "$LOG_FILE" | cut -f1)
    echo "日志:   $LOG_FILE ($SIZE)"
    echo ""
    echo "── 最近5条日志 ──"
    tail -5 "$LOG_FILE" 2>/dev/null || echo "(无日志)"
fi
echo "════════════════════════════════════════"
