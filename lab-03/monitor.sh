#!/usr/bin/env bash
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${MONITOR_CONFIG:-$SCRIPT_DIR/config/monitor.conf}"

if [ -f "$CONFIG_FILE" ]; then
    set -a
    # shellcheck disable=SC1090
    . "$CONFIG_FILE"
    set +a
fi

CPU_THRESHOLD="${CPU_THRESHOLD:-85}"
MEM_THRESHOLD="${MEM_THRESHOLD:-85}"
DISK_THRESHOLD="${DISK_THRESHOLD:-85}"
DISK_PATH="${DISK_PATH:-/}"
WATCH_SERVICES="${WATCH_SERVICES:-}"
WATCH_PROCESSES="${WATCH_PROCESSES:-}"
LOG_FILE="${LOG_FILE:-$SCRIPT_DIR/logs/monitor.log}"

mkdir -p "$(dirname "$LOG_FILE")"

TIMESTAMP="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
HOST_NAME="$(hostname 2>/dev/null || echo "unknown-host")"
ALERT_COUNT=0

log_event() {
    local level="$1"
    local metric="$2"
    local message="$3"
    local line="[$TIMESTAMP] [$HOST_NAME] [$level] [$metric] $message"
    printf '%s\n' "$line" >> "$LOG_FILE"
    printf '%s\n' "$line"
}

get_cpu_usage() {
    if [ -r /proc/stat ]; then
        local cpu1 idle1 total1 cpu2 idle2 total2
        read -r _ cpu1 _ < <(grep '^cpu ' /proc/stat)
        idle1="$(awk '{print $4 + $5}' <<<"$cpu1")"
        total1="$(awk '{s=0; for(i=1;i<=NF;i++) s+=$i; print s}' <<<"$cpu1")"
        sleep 1
        read -r _ cpu2 _ < <(grep '^cpu ' /proc/stat)
        idle2="$(awk '{print $4 + $5}' <<<"$cpu2")"
        total2="$(awk '{s=0; for(i=1;i<=NF;i++) s+=$i; print s}' <<<"$cpu2")"
        awk -v d_total="$((total2 - total1))" -v d_idle="$((idle2 - idle1))" '
            BEGIN {
                if (d_total <= 0) print 0;
                else printf "%.0f", ((d_total - d_idle) * 100) / d_total;
            }'
    elif command -v powershell.exe >/dev/null 2>&1; then
        powershell.exe -NoProfile -Command "
            try {
                \$v = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
                [math]::Round([double]\$v)
            } catch { 0 }
        " 2>/dev/null | tr -d '\r'
    else
        echo "0"
    fi
}

get_mem_usage() {
    if [ -r /proc/meminfo ]; then
        awk '
            /MemTotal:/ { total = $2 }
            /MemAvailable:/ { avail = $2 }
            END {
                if (total > 0 && avail >= 0) printf "%.0f", ((total - avail) * 100) / total;
                else print 0;
            }' /proc/meminfo
    elif command -v powershell.exe >/dev/null 2>&1; then
        powershell.exe -NoProfile -Command "
            try {
                \$os = Get-CimInstance Win32_OperatingSystem
                \$used = (\$os.TotalVisibleMemorySize - \$os.FreePhysicalMemory) / \$os.TotalVisibleMemorySize * 100
                [math]::Round([double]\$used)
            } catch { 0 }
        " 2>/dev/null | tr -d '\r'
    else
        echo "0"
    fi
}

get_disk_usage() {
    local target="$1"
    if [[ "$target" =~ ^[A-Za-z]:/?$ ]] && [ -d "/${target:0:1}" ]; then
        target="/${target:0:1}"
    fi
    df -P "$target" 2>/dev/null | awk 'NR==2 {gsub(/%/, "", $5); print $5}'
}

check_service() {
    local svc="$1"
    if command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet "$svc" 2>/dev/null; then
        return 0
    elif command -v service >/dev/null 2>&1 && service "$svc" status >/dev/null 2>&1; then
        return 0
    elif command -v powershell.exe >/dev/null 2>&1; then
        local state
        state="$(powershell.exe -NoProfile -Command "
            try { (Get-Service -Name '$svc' -ErrorAction Stop).Status } catch { 'Missing' }
        " 2>/dev/null | tr -d '\r')"
        [ "$state" = "Running" ] && return 0
    fi
    return 1
}

check_process() {
    local proc="$1"
    if command -v pgrep >/dev/null 2>&1; then
        pgrep -f "$proc" >/dev/null 2>&1 && return 0
    elif command -v powershell.exe >/dev/null 2>&1; then
        local found
        found="$(powershell.exe -NoProfile -Command "
            if (Get-Process -ErrorAction SilentlyContinue | Where-Object { \$_.ProcessName -like '*$proc*' }) { 'OK' }
        " 2>/dev/null | tr -d '\r')"
        [ "$found" = "OK" ] && return 0
    fi
    return 1
}

cpu_val="$(get_cpu_usage)"
if [ "${cpu_val:-0}" -gt "$CPU_THRESHOLD" ]; then
    log_event "ALERT" "CPU" "CPU usage ${cpu_val}% exceeded threshold ${CPU_THRESHOLD}%"
    ALERT_COUNT=$((ALERT_COUNT + 1))
else
    log_event "OK" "CPU" "CPU usage ${cpu_val}% within threshold ${CPU_THRESHOLD}%"
fi

mem_val="$(get_mem_usage)"
if [ "${mem_val:-0}" -gt "$MEM_THRESHOLD" ]; then
    log_event "ALERT" "MEMORY" "Memory usage ${mem_val}% exceeded threshold ${MEM_THRESHOLD}%"
    ALERT_COUNT=$((ALERT_COUNT + 1))
else
    log_event "OK" "MEMORY" "Memory usage ${mem_val}% within threshold ${MEM_THRESHOLD}%"
fi

disk_val="$(get_disk_usage "$DISK_PATH")"
if [ -z "$disk_val" ]; then
    log_event "ALERT" "DISK" "Unable to read disk usage for path ${DISK_PATH}"
    ALERT_COUNT=$((ALERT_COUNT + 1))
elif [ "$disk_val" -gt "$DISK_THRESHOLD" ]; then
    log_event "ALERT" "DISK" "Disk usage ${disk_val}% on ${DISK_PATH} exceeded threshold ${DISK_THRESHOLD}%"
    ALERT_COUNT=$((ALERT_COUNT + 1))
else
    log_event "OK" "DISK" "Disk usage ${disk_val}% on ${DISK_PATH} within threshold ${DISK_THRESHOLD}%"
fi

if [ -n "$WATCH_SERVICES" ]; then
    for svc in $WATCH_SERVICES; do
        if check_service "$svc"; then
            log_event "OK" "SERVICE" "Service $svc is active"
        else
            log_event "ALERT" "SERVICE" "Service $svc is not active"
            ALERT_COUNT=$((ALERT_COUNT + 1))
        fi
    done
fi

if [ -n "$WATCH_PROCESSES" ]; then
    for proc in $WATCH_PROCESSES; do
        if check_process "$proc"; then
            log_event "OK" "PROCESS" "Process $proc is running"
        else
            log_event "ALERT" "PROCESS" "Process $proc is not running"
            ALERT_COUNT=$((ALERT_COUNT + 1))
        fi
    done
fi

if [ "$ALERT_COUNT" -gt 0 ]; then
    exit 1
fi

exit 0