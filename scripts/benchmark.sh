#!/usr/bin/env bash
# Ping a destination and write one CSV row per probe (lost probes included).
# Give CONTAINER to run ping inside the simulated UE: that is what proves the 5G path.
set -euo pipefail
if [[ $# -lt 3 ]]; then
  echo 'Usage: [INTERVAL=1] benchmark.sh DESTINATION COUNT OUTPUT.csv [SOURCE_INTERFACE] [CONTAINER]' >&2
  echo 'Example: benchmark.sh 172.30.0.100 20 results/ping.csv uesimtun0 nr_ue' >&2; exit 2
fi
DST="$1"; COUNT="$2"; OUT="$3"; IFACE="${4:-}"; CONTAINER="${5:-}"
[[ "$COUNT" =~ ^[1-9][0-9]*$ ]] || { echo 'COUNT must be a positive integer' >&2; exit 2; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$(dirname "$OUT")"
CMD=(ping -n -D -c "$COUNT" -i "${INTERVAL:-1}" -W 2)
if [[ -n "$IFACE" ]]; then CMD+=(-I "$IFACE"); fi
CMD+=("$DST")
if [[ -n "$CONTAINER" ]]; then CMD=(docker exec "$CONTAINER" "${CMD[@]}")
else echo 'Warning: no CONTAINER given, pinging from the host. This does not test the 5G path.' >&2; fi
RAW="${OUT%.csv}.raw.txt"
"${CMD[@]}" > "$RAW" 2>&1 || true   # ping exits 1 on loss; the parser rejects real failures
tail -n 4 "$RAW"
python3 "$HERE/parse_ping.py" "$RAW" "$OUT" "$DST"
