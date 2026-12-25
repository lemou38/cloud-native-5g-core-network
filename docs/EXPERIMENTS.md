# Experiment protocol

| ID | Hypothesis | Method | Required evidence |
|---|---|---|---|
| E01 | UE can register | Start core, gNB, UE; check AMF logs | Registration logs and NAS/NGAP pcap |
| E02 | UE can establish PDU session | Inspect SMF/UPF and UE TUN | Session logs, UE IP and routing table |
| E03 | User-plane connectivity works | Run ping from UE namespace or tunnel | Raw ping output and CSV |
| E04 | Throughput is measurable | Run controlled iperf3 client/server across UE path | Raw iperf3 JSON |
| E05 | Recovery can be characterized | Restart one selected NF under controlled conditions | Timestamped before/after logs and recovery time |

## Running them

`bash scripts/run_lab.sh` runs E01 to E05 and saves the raw files. To repeat one measurement on a running lab:

```bash
bash scripts/benchmark.sh 172.30.0.100 20 results/ping.csv uesimtun0 nr_ue
python3 scripts/analyze_kpis.py --ping results/ping.csv --out results/summary.json
```

Packet loss is computed from the CSV, which has one row per probe sent. Never substitute a host-side ping for UE connectivity.

For iperf3 JSON add `--iperf path/to/iperf3.json`.

## Results (25 December 2026)

| Metric | Run 1 | Run 2 | Experiment |
|---|---|---|---|
| UE registration success | 5/5 | 10/10 | E01 |
| Accepted at first attempt | **4/5** | 10/10 | E01 |
| PDU session success | 5/5 | 10/10 | E02 |
| Median time from UE start to PDU session | 234 ms | 234 ms | E02 |
| Median RTT, UE to data network | 0.66 ms | 0.39 ms | E03 |
| 95th percentile RTT | 1.40 ms | 0.68 ms | E03 |
| Packet loss | 0/50 | 0/50 | E03 |
| TCP throughput, uplink | 852 Mbps | 630 Mbps | E04 |
| TCP throughput, downlink | 1009 Mbps | 730 Mbps | E04 |
| Automatic recovery after UPF restart | 1/1 | 5/5 | E05 |
| Traffic interruption after UPF restart | 0.42 s | 0.62 s (all 5) | E05 |

Raw evidence: [run 1](../evidence/run-51770012990/) ([GitHub log](https://github.com/lemou38/cloud-native-5g-core-network/actions/runs/51770012990)), [run 2](../evidence/run-51770900739/) ([GitHub log](https://github.com/lemou38/cloud-native-5g-core-network/actions/runs/51770900739)).

### Observations

- **E01, run 1:** the first registration was rejected with cause 90 after an HTTP 504 in the core. The UE retried after its 10 s T3511 timer and succeeded. Likely cause: UDR, needed for authentication, was still waiting for MongoDB. PCF, which has the same dependency, registered with the NRF only 5 s after that attempt. The UDR log of run 1 was not kept, so this is inferred. Starting MongoDB first and waiting for every function removed the rejection in run 2.
- **E01, authentication:** in both runs the UE's first authentication triggers a synchronisation failure (SQN out of range), then succeeds. This is the normal SQN resynchronisation of a newly created subscriber.
- **E05:** after each restart the SMF detects that the UPF restarted and restores the session over PFCP (`PFCP restoration` in `logs/smf.txt`). The UE does not need to register again.

### Limits

- UERANSIM simulates the radio link. These numbers say nothing about over-the-air 5G performance.
- Every function runs on one 4-vCPU GitHub-hosted machine, so RTT and throughput mostly reflect that machine. The two runs used different machines, which may explain their differences.
- The test subscriber is limited to 1 Gbps (AMBR), so this setting may cap the downlink result of run 1.
- One UE only. The interruption time is measured with a ping every 0.2 s, so it is accurate to about 0.2 s.
