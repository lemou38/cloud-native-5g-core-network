# Cloud-Native 5G Core Network — Telecom Engineering Lab

A reproducible **5G Standalone (SA) engineering study** based on Open5GS, UERANSIM, Linux containers, protocol inspection and Python-based KPI analysis.

> **Status: working simulated 5G SA network, deployed and measured automatically on GitHub Actions.** The 5G software itself comes from Open5GS, UERANSIM and `docker_open5gs`; this repository adds the automation, experiments, measurement tools and analysis. It runs on Docker Compose; a Kubernetes deployment has not been done yet.

## Results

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

Raw evidence: [run 1](evidence/run-51770012990/) ([GitHub log](https://github.com/lemou38/cloud-native-5g-core-network/actions/runs/51770012990)), [run 2](evidence/run-51770900739/) ([GitHub log](https://github.com/lemou38/cloud-native-5g-core-network/actions/runs/51770900739)).

**What run 1 revealed:** the first UE registration was rejected (HTTP 504 inside the core). The most likely cause is that UDR, which serves authentication data from MongoDB, was not ready: PCF, which also depends on MongoDB, registered with the NRF only 5 s later. The UDR log of run 1 was not kept, so this is an inference. `run_lab.sh` now starts MongoDB first and waits for each network function to register; run 2 had no rejection.

**How the 5G path is proven:** the test server sits on a separate network attached only to the UPF. The UE reaches it through `uesimtun0`, the capture shows that traffic inside GTP-U, and the same ping outside the tunnel fails.

### Limits

- UERANSIM simulates the radio link. These numbers say nothing about over-the-air 5G performance.
- Every function runs on one 4-vCPU GitHub-hosted machine, so RTT and throughput mostly reflect that machine. The two runs used different machines, which may explain their differences.
- The test subscriber is limited to 1 Gbps (AMBR), so this setting may cap the downlink result of run 1.
- One UE only. The interruption time is measured with a ping every 0.2 s, so it is accurate to about 0.2 s.

## Architecture

```mermaid
flowchart LR
 UE[UERANSIM UE] --> gNB[UERANSIM gNB]
 gNB -->|N2 / NGAP + NAS| AMF[Open5GS AMF]
 gNB -->|N3 / GTP-U| UPF[Open5GS UPF]
 AMF --- NRF[NRF / AUSF / UDM / UDR]
 AMF --- SMF[SMF]
 SMF -->|N4 / PFCP| UPF
 UPF -->|N6| DN[Data network]
```

## What is included

- `scripts/bootstrap.sh`: fetches the `docker_open5gs` lab at a pinned commit.
- `scripts/run_lab.sh`: deploys the core, gNB and UE, then runs experiments E01-E05.
- `scripts/build_report.py`: builds the results table from the raw files.
- `.github/workflows/5g-lab.yml`: runs all of this on GitHub.
- `evidence/`: raw logs, captures and measurements of each run.
- `scripts/preflight.sh`: checks host prerequisites and common Linux kernel dependencies.
- `scripts/collect_diagnostics.sh`: records Docker service state and network environment.
- `scripts/benchmark.sh`: pings from inside the UE and records every probe, lost ones included.
- `scripts/analyze_kpis.py`: summarizes measured latency, packet loss and throughput samples.
- `scripts/analyze_pcap.sh`: extracts relevant 5G protocol fields from a pcap using `tshark`.
- `config/experiment.example.json`: repeatable experiment metadata.
- `docs/`: deployment, protocol-analysis, experiment and CV guidance.
- `tests/`: automated unit tests for the analysis code.

## Quick start (Ubuntu 22.04/24.04 recommended)

```bash
sudo apt update
sudo apt install -y git curl python3 python3-venv iputils-ping iperf3 tcpdump tshark
bash scripts/preflight.sh
bash scripts/bootstrap.sh
```

Add `sudo modprobe sctp` if preflight reports SCTP as missing, then:

```bash
bash scripts/run_lab.sh
```

Results are written to `results/lab-<date>/`. To run it on GitHub instead, push a change in `scripts/` to a branch named `lab/...`; the evidence is committed back to that branch.

## Measure by hand

With the lab running:

```bash
bash scripts/benchmark.sh 172.30.0.100 20 results/ping.csv uesimtun0 nr_ue
python3 scripts/analyze_kpis.py --ping results/ping.csv --out results/summary.json
python3 -m unittest discover -s tests -v
```

The last two arguments of `benchmark.sh` run the ping inside the UE. Without them it runs on the host, which does not test the 5G path.

## Research questions

1. How reliably does a simulated UE register with a containerized 5G SA core?
2. How do control-plane signaling and PDU-session establishment behave?
3. How do RTT, loss and throughput change under different test loads?
4. How do service restarts affect registration and session recovery?

## Academic integrity

Credit upstream components, disclose modifications, attach raw captures and logs, and separate simulated conditions from real radio measurements. UERANSIM is a software simulator: no real over-the-air 5G performance is measured.

## License

This original scaffold is MIT-licensed. Third-party dependencies retain their own licenses. See `LICENSE` and `THIRD_PARTY.md`.
