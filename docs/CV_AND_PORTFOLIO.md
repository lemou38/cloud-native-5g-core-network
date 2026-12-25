# Portfolio and CV guidance

## Wording supported by the evidence

**5G Standalone Core Network Lab (simulated) | Open5GS, UERANSIM, Docker, Python, GitHub Actions**
- Automated the deployment of a containerized 5G SA core with a simulated gNB and UE: 10/10 registrations and PDU sessions in the latest run.
- Captured NGAP/NAS, PFCP and GTP-U traffic and verified user-plane connectivity through the UPF.
- Investigated a rejected first UE registration, traced it to a probable startup race with MongoDB, and removed it by fixing the startup order.
- Measured session recovery after UPF restarts: 5/5 automatic, about 0.6 s of interruption.

Always say that the network is simulated. Do not claim Kubernetes: it has not been deployed. Development of the automation was assisted by an AI tool; be ready to explain every step and to disclose this where asked.

Only include a bullet if you personally performed and verified it. Add quantitative numbers only with traceable evidence. Do not imply that third-party Open5GS/UERANSIM source code is your own.

## Suggested GitHub screenshots

1. Architecture diagram and versions/commit identifiers.
2. Docker container status.
3. UE registration and PDU session logs (redacted).
4. Wireshark protocol capture.
5. KPI table and plots based on measured data.

## Suggested academic research framing

**Research theme:** Observability and reliability of a containerized 5G Standalone core under controlled simulated UE workloads.
