#!/usr/bin/env python3
"""Convert raw `ping -D` output to CSV: one row per probe sent, lost ones included."""
import argparse, csv, datetime, re, sys
from pathlib import Path

REPLY = re.compile(r'^(?:\[(\d+\.\d+)\]\s*)?.*icmp_seq=(\d+).*?time[=<]([\d.]+)\s*ms')
SENT = re.compile(r'(\d+) packets transmitted')
FIELDS = ['timestamp_utc', 'destination', 'icmp_seq', 'rtt_ms', 'status']

def parse_ping(text, destination):
    """Timestamps are those printed by ping when each reply arrived, not parse time."""
    m = SENT.search(text)
    if not m:
        raise ValueError('ping did not run to completion: no "packets transmitted" line')
    replies = {}
    for line in text.splitlines():
        r = REPLY.match(line.strip())
        if r and int(r[2]) not in replies:  # ignore duplicate replies
            replies[int(r[2])] = (r[1], float(r[3]))
    rows = []
    for seq in range(1, int(m[1]) + 1):
        ts, rtt = replies.get(seq, (None, None))
        iso = datetime.datetime.fromtimestamp(float(ts), datetime.timezone.utc).isoformat() if ts else ''
        rows.append({'timestamp_utc': iso, 'destination': destination, 'icmp_seq': seq,
                     'rtt_ms': '' if rtt is None else rtt, 'status': 'lost' if rtt is None else 'received'})
    return rows

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw'); ap.add_argument('csv'); ap.add_argument('destination')
    a = ap.parse_args()
    try:
        rows = parse_ping(Path(a.raw).read_text(encoding='utf-8', errors='replace'), a.destination)
    except ValueError as e:
        sys.exit(f'Error: {e}')
    with open(a.csv, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, FIELDS, lineterminator='\n'); w.writeheader(); w.writerows(rows)
    print(f"{sum(r['status'] == 'received' for r in rows)}/{len(rows)} replies written to {a.csv}")

if __name__ == '__main__':
    main()
