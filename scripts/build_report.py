#!/usr/bin/env python3
"""Build summary.json and SUMMARY.md from the raw files of one run_lab.sh run."""
import csv, datetime, json, re, statistics, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_kpis import summarize_iperf, summarize_ping

STAMP = re.compile(r'\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+)\]')

def ue_cycle(text):
    """Time from the UE's first log line to registration and to the PDU session."""
    first = reg = pdu = None
    for line in text.splitlines():
        m = STAMP.search(line)
        if not m: continue
        t = datetime.datetime.strptime(m[1], '%Y-%m-%d %H:%M:%S.%f')
        first = first or t
        if 'Initial Registration is successful' in line: reg = reg or t
        if re.search(r'PDU session\[\d+\] is successful', line): pdu = pdu or t
    ms = lambda t: None if t is None else round((t - first).total_seconds() * 1000)
    return {'registered': reg is not None, 'pdu_session': pdu is not None,
            'registration_ms': ms(reg), 'pdu_session_ms': ms(pdu)}

def recovery(path, restart_epoch):
    """Longest silence that ends after the restart, from ping's own timestamps."""
    with open(path, newline='', encoding='utf-8') as f: rows = list(csv.DictReader(f))
    seen = [datetime.datetime.fromisoformat(r['timestamp_utc']).timestamp() for r in rows if r['timestamp_utc']]
    lost = sum(r['status'] == 'lost' for r in rows)
    out = {'probes': len(rows), 'lost': lost, 'recovered': False, 'outage_s': None}
    if not any(t < restart_epoch for t in seen):
        out['note'] = 'no reply before the restart: test not valid'; return out
    tail = [r['status'] for r in rows[-25:]]
    gaps = [b - a for a, b in zip(seen, seen[1:]) if b > restart_epoch]
    if gaps and 'received' in tail: out.update(recovered=True, outage_s=round(max(gaps), 2))
    return out

def main():
    ev = Path(sys.argv[1]); read = lambda n: (ev / n).read_text(encoding='utf-8', errors='replace')
    cycles = [ue_cycle(p.read_text(encoding='utf-8', errors='replace')) for p in sorted(ev.glob('ue-cycles/*.txt'))]
    s = {'environment': dict(l.split(': ', 1) for l in read('environment.txt').splitlines()), 'ue_cycles': cycles,
         'ping': summarize_ping(ev / 'ping.csv')}
    for d in ('uplink', 'downlink'):
        try: s['iperf3_' + d] = summarize_iperf(ev / f'iperf3_{d}.json')
        except (OSError, ValueError) as e: s['iperf3_' + d] = {'error': str(e)}
    try: s['upf_restart'] = recovery(ev / 'recovery.csv', float(read('upf_restart_epoch.txt')))
    except (OSError, ValueError) as e: s['upf_restart'] = {'error': str(e)}
    if (ev / 'ue_restart_epoch.txt').exists():
        s['after_ue_restart'] = ue_cycle(read('ue_after_recovery.txt')) if (ev / 'ue_after_recovery.txt').exists() else {}
        if (ev / 'ping_after_ue_restart.csv').exists(): s['after_ue_restart']['ping'] = summarize_ping(ev / 'ping_after_ue_restart.csv')
    s['negative_control_isolated'] = ' 0 received' in read('negative_control.txt')
    if (ev / 'protocols.tsv').exists():
        rows = list(csv.DictReader(read('protocols.tsv').splitlines(), delimiter='\t'))
        c = Counter()
        for r in rows:
            p = r['frame.protocols'].split(':')
            c.update({n for n in ('ngap', 'nas-5gs', 'pfcp', 'gtp') if n in p})
        s['captured_packets'] = dict(c)
    (ev / 'summary.json').write_text(json.dumps(s, indent=2) + '\n', encoding='utf-8')

    n = len(cycles); f = lambda v, u='': 'not measured' if v is None else f'{v:.2f}{u}' if isinstance(v, float) else f'{v}{u}'
    med = lambda k: (lambda v: statistics.median(v) if v else None)([c[k] for c in cycles if c[k] is not None])
    p, r = s['ping'], s['upf_restart']
    table = [('UE registration success', f"{sum(c['registered'] for c in cycles)}/{n}", 'E01'),
             ('PDU session success', f"{sum(c['pdu_session'] for c in cycles)}/{n}", 'E02'),
             ('Median time from UE start to registration', f(med('registration_ms'), ' ms'), 'E01'),
             ('Median time from UE start to PDU session', f(med('pdu_session_ms'), ' ms'), 'E02'),
             ('Median RTT', f(p.get('rtt_median_ms'), ' ms'), 'E03'), ('95th percentile RTT', f(p.get('rtt_p95_ms'), ' ms'), 'E03'),
             ('Packet loss', f"{p['packet_loss_percent']} % ({p['sent'] - p['received']}/{p['sent']})", 'E03'),
             ('Data network unreachable outside the tunnel', 'yes' if s['negative_control_isolated'] else 'NO', 'E03'),
             ('TCP throughput, uplink', f(s['iperf3_uplink'].get('throughput_mbps'), ' Mbps'), 'E04'),
             ('TCP throughput, downlink', f(s['iperf3_downlink'].get('throughput_mbps'), ' Mbps'), 'E04'),
             ('Traffic interruption after UPF restart', f(r.get('outage_s'), ' s') if r.get('recovered') else
              r.get('note') or r.get('error') or 'no automatic recovery within the test', 'E05')]
    md = ['# Measured results', '', f"Run of {s['environment'].get('date_utc')}. Simulated radio (UERANSIM), all functions on one host.", '',
          '| Metric | Result | Experiment |', '|---|---|---|'] + [f'| {a} | {b} | {c} |' for a, b, c in table]
    (ev / 'SUMMARY.md').write_text('\n'.join(md) + '\n', encoding='utf-8'); print('\n'.join(md))

if __name__ == '__main__':
    main()
