#!/bin/bash
set -euo pipefail

DATA_DIR=/etc/dnsmasq-data
CONF="$DATA_DIR/dnsmasq.conf"
ENABLED="$DATA_DIR/enabled"
LEASE="$DATA_DIR/dnsmasq.leases"
PID_FILE=/tmp/dnsmasq.pid

mkdir -p "$DATA_DIR"
touch "$LEASE"

stop_dnsmasq() {
  if [[ -f "$PID_FILE" ]]; then
    pid=$(cat "$PID_FILE" || true)
    if [[ -n "${pid:-}" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
    rm -f "$PID_FILE"
  fi
  pkill -x dnsmasq 2>/dev/null || true
}

start_dnsmasq() {
  if [[ ! -f "$CONF" ]]; then
    echo "dnsmasq conf missing: $CONF"
    return 1
  fi
  touch "$LEASE"
  stop_dnsmasq
  # strip accidental @parent from interface= lines if present
  if grep -q '^interface=.*@' "$CONF"; then
    sed -i 's/^interface=\([^@]*\)@.*/interface=\1/' "$CONF"
    echo "normalized interface= in $CONF"
  fi
  # fix lease path if written for app container
  if grep -q '^dhcp-leasefile=/data/' "$CONF"; then
    sed -i 's|^dhcp-leasefile=/data/dnsmasq/|dhcp-leasefile=/etc/dnsmasq-data/|' "$CONF"
    echo "normalized dhcp-leasefile in $CONF"
  fi
  dnsmasq --conf-file="$CONF" --pid-file="$PID_FILE" --keep-in-foreground &
  echo $! > "$PID_FILE"
  echo "dnsmasq started pid=$(cat "$PID_FILE")"
  cat "$CONF"
}

conf_mtime() {
  if [[ -f "$CONF" ]]; then
    stat -c %Y "$CONF" 2>/dev/null || stat -f %m "$CONF" 2>/dev/null || echo 0
  else
    echo 0
  fi
}

echo "DHCP controller watching $ENABLED"
was_enabled=0
last_mtime=0
while true; do
  if [[ -f "$ENABLED" ]]; then
    mtime=$(conf_mtime)
    if [[ "$was_enabled" -eq 0 ]]; then
      start_dnsmasq || true
      was_enabled=1
      last_mtime=$mtime
    elif [[ "$mtime" != "$last_mtime" ]]; then
      echo "dnsmasq.conf changed — restarting"
      start_dnsmasq || true
      last_mtime=$mtime
    elif [[ -f "$PID_FILE" ]] && ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "dnsmasq died — restarting"
      start_dnsmasq || true
      last_mtime=$mtime
    fi
  else
    if [[ "$was_enabled" -eq 1 ]]; then
      echo "DHCP disabled — stopping dnsmasq"
      stop_dnsmasq
      was_enabled=0
      last_mtime=0
    fi
  fi
  sleep 2
done
