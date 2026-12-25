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
    return {'registered': reg is not None, 'first_attempt': reg is not None and 'Initial Registration failed' not in text, 'pdu_session': pdu is not None,
            'registration_ms': ms(reg), 'pdu_session_ms': ms(pdu)}

def recovery(path, restarts):
    """For each restart, the longest silence between replies before the next restart."""
    with open(path, newline='', encoding='utf-8') as f: rows = list(csv.DictReader(f))
    seen = [datetime.datetime.fromisoformat(r['timestamp_utc']).timestamp() for r in rows if r['timestamp_utc']]
    out = {'probes': len(rows), 'lost': sum(r['status'] == 'lost' for r in rows), 'restarts': []}
    tail_ok = 'received' in [r['status'] for r in rows[-10:]]
    for i, start in enumerate(restarts):
        end = restarts[i + 1] if i + 1 < len(restarts) else None
        gaps = [b - a for a, b in zip(seen, seen[1:]) if start < b and (end is None or b <= end)]
        # Traffic must still be flowing at the end of the window to count as recovered.
        flowing = tail_ok if end is None else any(end - 3 < t <= end for t in seen)
        ok = bool(gaps) and flowing
        out['restarts'].append({'recovered': ok, 'outage_s': round(max(gaps), 2) if ok else None})
    return out

def main():
    ev = Path(sys.argv[1]); read = lambda n: (ev / n).read_text(encoding='utf-8', errors='replace')
    cycles = [ue_cycle(p.read_text(encoding='utf-8', errors='replace')) for p in sorted(ev.glob('ue-cycles/*.txt'))]
    s = {'environment': dict(l.split(': ', 1) for l in read('environment.txt').splitlines()), 'ue_cycles': cycles,
         'ping': summarize_ping(ev / 'ping.csv')}
    for d in ('uplink', 'downlink'):
        try: s['iperf3_' + d] = summarize_iperf(ev / f'iperf3_{d}.json')
        except (OSError, ValueError) as e: s['iperf3_' + d] = {'error': str(e)}
    try: s['upf_restart'] = recovery(ev / 'recovery.csv', [float(x) for x in read('upf_restart_epoch.txt').split()])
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
    ups = r.get('restarts', []); outs = [x['outage_s'] for x in ups if x['recovered']]
    table = [('UE registration success', f"{sum(c['registered'] for c in cycles)}/{n}", 'E01'),
             ('UE registration accepted at first attempt', f"{sum(c['first_attempt'] for c in cycles)}/{n}", 'E01'),
             ('PDU session success', f"{sum(c['pdu_session'] for c in cycles)}/{n}", 'E02'),
             ('Median time from UE start to registration', f(med('registration_ms'), ' ms'), 'E01'),
             ('Median time from UE start to PDU session', f(med('pdu_session_ms'), ' ms'), 'E02'),
             ('Median RTT', f(p.get('rtt_median_ms'), ' ms'), 'E03'), ('95th percentile RTT', f(p.get('rtt_p95_ms'), ' ms'), 'E03'),
             ('Packet loss', f"{p['packet_loss_percent']} % ({p['sent'] - p['received']}/{p['sent']})", 'E03'),
             ('Data network unreachable outside the tunnel', 'yes' if s['negative_control_isolated'] else 'NO', 'E03'),
             ('TCP throughput, uplink', f(s['iperf3_uplink'].get('throughput_mbps'), ' Mbps'), 'E04'),
             ('TCP throughput, downlink', f(s['iperf3_downlink'].get('throughput_mbps'), ' Mbps'), 'E04'),
             ('Automatic recovery after UPF restart', r.get('error') or f'{len(outs)}/{len(ups)}', 'E05'),
             ('Traffic interruption after UPF restart, median (min-max)',
              f'{statistics.median(outs):.2f} s ({min(outs):.2f}-{max(outs):.2f})' if outs else 'not measured', 'E05')]
    md = ['# Measured results', '', f"Run of {s['environment'].get('date_utc')}. Simulated radio (UERANSIM), all functions on one host.", '',
          '| Metric | Result | Experiment |', '|---|---|---|'] + [f'| {a} | {b} | {c} |' for a, b, c in table]
    (ev / 'SUMMARY.md').write_text('\n'.join(md) + '\n', encoding='utf-8'); print('\n'.join(md))

if __name__ == '__main__':
    main()
