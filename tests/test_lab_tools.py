import csv,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from parse_ping import parse_ping,FIELDS
from analyze_kpis import summarize_ping
from build_report import recovery,ue_cycle

RAW='''PING 1.1.1.1 (1.1.1.1) 56(84) bytes of data.
[1700000000.000000] 64 bytes from 1.1.1.1: icmp_seq=1 ttl=5 time=10.0 ms
[1700000002.000000] 64 bytes from 1.1.1.1: icmp_seq=3 ttl=5 time=20.0 ms

--- 1.1.1.1 ping statistics ---
3 packets transmitted, 2 received, 33.3333% packet loss, time 2002ms
'''

def write(d,rows):
    p=Path(d)/'p.csv'
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,FIELDS);w.writeheader();w.writerows(rows)
    return p

class TestLabTools(unittest.TestCase):
    def test_lost_probe_counted_without_sent(self):
        with tempfile.TemporaryDirectory() as d:
            s=summarize_ping(write(d,parse_ping(RAW,'1.1.1.1')))
        self.assertEqual((s['sent'],s['received'],s['packet_loss_percent']),(3,2,33.33))
    def test_timestamps_come_from_ping(self):
        r=parse_ping(RAW,'x')
        self.assertTrue(r[0]['timestamp_utc'].endswith('22:13:20+00:00'))
        self.assertTrue(r[2]['timestamp_utc'].endswith('22:13:22+00:00'))
        self.assertEqual(r[1]['status'],'lost')
    def test_failed_ping_is_an_error(self):
        with self.assertRaises(ValueError): parse_ping('ping: unknown iface uesimtun0','x')
    def test_total_loss(self):
        with tempfile.TemporaryDirectory() as d:
            s=summarize_ping(write(d,parse_ping('3 packets transmitted, 0 received','x')))
        self.assertEqual(s['packet_loss_percent'],100)
    def test_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            p=write(d,parse_ping(RAW,'x'))
            self.assertEqual(recovery(p,[1700000000.5])['restarts'],[{'recovered':True,'outage_s':2.0}])
            self.assertFalse(recovery(p,[1700000003])['restarts'][0]['recovered'])
            # silent until the next restart: not recovered
            self.assertFalse(recovery(p,[1700000002.5,1700000009])['restarts'][0]['recovered'])
    def test_ue_cycle(self):
        c=ue_cycle('[2026-01-01 10:00:00.000] [nas] [info] start\n[2026-01-01 10:00:00.250] [nas] [info] Initial Registration is successful\n')
        self.assertEqual((c['registration_ms'],c['pdu_session'],c['first_attempt']),(250,False,True))
        c=ue_cycle('[2026-01-01 10:00:00.000] Initial Registration failed [X]\n[2026-01-01 10:00:10.000] Initial Registration is successful\n')
        self.assertEqual((c['registered'],c['first_attempt']),(True,False))
if __name__=='__main__':unittest.main()
