#!/usr/bin/env bash
# Deploy the 5G SA core + UERANSIM and run experiments E01-E05 on a Linux host.
# Every number comes from this run; a failed step stays visible as failed.
# Usage: bash scripts/run_lab.sh [EVIDENCE_DIR]     (CYCLES=10 registrations, RESTARTS=5)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
S="$ROOT/scripts"; UP="$ROOT/vendor/docker_open5gs"
mkdir -p "${1:-$ROOT/results/lab-$(date -u +%Y%m%dT%H%M%SZ)}"
EV="$(cd "${1:-$(ls -td "$ROOT"/results/lab-* | head -1)}" && pwd)"
CYCLES="${CYCLES:-10}"; RESTARTS="${RESTARTS:-5}"
SUDO=(); [[ $EUID -eq 0 ]] || SUDO=(sudo)
N6_NET=lab_n6; DN_IP=172.30.0.100
REG=ghcr.io/herlesupreeth
OPEN5GS="$REG/docker_open5gs@sha256:7c92cd60d40a3e41a2d6e211f297010851b60310a2237eb91d2501395c797766"
UERANSIM="$REG/docker_ueransim@sha256:cb0ccd058a5a4f11ba0d1721c848c7406a815c3fa68ff3416f324776f359f2b6"
CAP_PID=''

log() { printf '\n== %s %s\n' "$(date -u +%H:%M:%S)" "$*"; }
die() { echo "FAILED: $*" | tee -a "$EV/failure.txt" >&2; exit 1; }
wait_for() { # wait_for SECONDS DESCRIPTION COMMAND...
  local end=$((SECONDS + $1)) what="$2"; shift 2
  until "$@" >/dev/null 2>&1; do ((SECONDS < end)) || return 1; sleep 1; done; echo "ok: $what"
}
logs_have() { docker logs "$1" 2>&1 | grep -aE "$2"; }
file_has() { "${SUDO[@]}" grep -aE "$2" "$UP/log/$1"; }
stop_capture() { if [[ -n "$CAP_PID" ]]; then "${SUDO[@]}" pkill -INT -f "tcpdump.*$EV/5g-lab.pcap" || true; wait "$CAP_PID" 2>/dev/null || true; CAP_PID=''; fi; }
collect() {
  stop_capture
  mkdir -p "$EV/logs"
  docker ps -a --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}' > "$EV/docker_ps.txt" 2>&1 || true
  for f in amf smf upf nrf udr pcf; do "${SUDO[@]}" cat "$UP/log/$f.log" > "$EV/logs/$f.txt" 2>/dev/null || true; done
  for c in nr_gnb nr_ue amf smf upf dn; do docker logs "$c" > "$EV/logs/$c.container.txt" 2>&1 || true; done
}
trap collect EXIT
cd "$UP"

log 'Host prerequisites'
"${SUDO[@]}" modprobe sctp || die 'the kernel has no SCTP module (needed by N2/NGAP)'
[[ -e /dev/net/tun ]] || "${SUDO[@]}" modprobe tun || die 'no TUN device'
"${SUDO[@]}" sysctl -qw net.ipv4.ip_forward=1

log 'Images (pinned by digest)'
docker pull -q "$OPEN5GS"; docker tag "$OPEN5GS" docker_open5gs
docker pull -q "$UERANSIM"; docker tag "$UERANSIM" docker_ueransim
{ echo "date_utc: $(date -u +%FT%TZ)"; echo "kernel: $(uname -r)"; echo "cpus: $(nproc)"
  echo "os: $(. /etc/os-release && echo "$PRETTY_NAME")"; echo "docker: $(docker version -f '{{.Server.Version}}')"
  echo "docker_open5gs commit: $(git rev-parse HEAD)"; echo "open5gs image: $OPEN5GS"; echo "ueransim image: $UERANSIM"
} | tee "$EV/environment.txt"

log 'Core network'
# MongoDB first: UDR and PCF retry only after ~10 s if the database is not ready,
# and a UE arriving meanwhile is rejected (seen in run 51770012990).
docker compose -f sa-deploy.yaml up -d mongo
wait_for 60 'MongoDB answers' docker exec mongo mongosh --quiet --eval 'db.runCommand({ping:1})' || die 'MongoDB'
docker compose -f sa-deploy.yaml up -d nrf scp ausf udr udm pcf bsf nssf amf smf upf
for nf in ausf udr udm pcf nssf amf smf; do
  wait_for 60 "$nf registered with the NRF" file_has "$nf.log" 'NF registered \[Heartbeat' || die "$nf not registered with the NRF"
done
wait_for 90 'SMF-UPF association (N4)' file_has smf.log 'PFCP associated' || die 'no PFCP association between SMF and UPF'
wait_for 60 'AMF listens on N2' file_has amf.log 'ngap_server' || die 'AMF does not listen for NGAP'

# Data network on its own Docker network: only the UPF is attached to it, so the
# UE can reach it through the 5G user plane and by no other route.
docker network create --subnet 172.30.0.0/24 "$N6_NET" >/dev/null
docker network connect "$N6_NET" upf
docker run -d --name dn --network "$N6_NET" --ip "$DN_IP" --entrypoint iperf3 docker_open5gs -s >/dev/null

log 'Test subscriber (public upstream lab values)'
set -a; . ./.env; set +a
docker exec -i mongo mongosh --quiet open5gs > "$EV/subscriber.txt" <<JS
const ambr = {downlink:{value:NumberInt(1),unit:NumberInt(3)},uplink:{value:NumberInt(1),unit:NumberInt(3)}};
db.subscribers.replaceOne({imsi:"$UE1_IMSI"}, {schema_version:NumberInt(1), imsi:"$UE1_IMSI",
  msisdn:[], imeisv:[], mme_host:[], mme_realm:[], purge_flag:[],
  security:{k:"$UE1_KI", op:"$UE1_OP", opc:null, amf:"$UE1_AMF"}, ambr:ambr,
  slice:[{_id:new ObjectId(), sst:NumberInt(1), default_indicator:true, session:[{_id:new ObjectId(),
    name:"internet", type:NumberInt(1), pcc_rule:[], ambr:ambr,
    qos:{index:NumberInt(9), arp:{priority_level:NumberInt(8), pre_emption_capability:NumberInt(1), pre_emption_vulnerability:NumberInt(1)}}}]}],
  access_restriction_data:NumberInt(32), subscriber_status:NumberInt(0), network_access_mode:NumberInt(0),
  subscribed_rau_tau_timer:NumberInt(12), __v:NumberInt(0)}, {upsert:true});
print("subscribers in database: " + db.subscribers.countDocuments({imsi:"$UE1_IMSI"}));
JS
grep -q 'subscribers in database: 1' "$EV/subscriber.txt" || die 'subscriber not stored'

log 'Capture on the core bridge (N2, N3, N4)'
BR="br-$(docker network inspect -f '{{.Id}}' docker_open5gs_default | cut -c1-12)"
"${SUDO[@]}" tcpdump -i "$BR" -s 0 -U -w "$EV/5g-lab.pcap" 'sctp or udp port 2152 or udp port 8805' 2> "$EV/tcpdump.txt" &
CAP_PID=$!; sleep 2

log 'gNB'
docker compose -f nr-gnb.yaml up -d
wait_for 60 'NG Setup' logs_have nr_gnb 'NG Setup procedure is successful' || die 'gNB not accepted by the AMF'

log "E01/E02: $CYCLES UE registrations and PDU sessions"
mkdir -p "$EV/ue-cycles"
for ((i = 1; i <= CYCLES; i++)); do
  docker compose -f nr-ue.yaml up -d --force-recreate
  wait_for 40 "cycle $i session up" logs_have nr_ue 'PDU session\[[0-9]+\] is successful' || echo "cycle $i: no session"
  docker logs nr_ue > "$EV/ue-cycles/ue-$i.txt" 2>&1
  if ((i < CYCLES)); then docker rm -f nr_ue >/dev/null; sleep 8; fi
done
docker exec nr_ue ip -4 -o addr show uesimtun0 | tee "$EV/ue_interface.txt" || die 'no UE tunnel'
UE_IP="$(awk '{split($4,a,"/"); print a[1]}' "$EV/ue_interface.txt")"
docker exec nr_ue sh -c 'ip rule; echo; ip route show table all | grep -v ^local' > "$EV/ue_routes.txt" || true
docker exec nr_ue sh -c 'for i in all default eth0 uesimtun0; do echo 2 > /proc/sys/net/ipv4/conf/$i/rp_filter; done'

log 'E03: user-plane ping, then the same ping outside the tunnel'
bash "$S/benchmark.sh" "$DN_IP" 50 "$EV/ping.csv" uesimtun0 nr_ue
docker exec nr_ue ping -n -c 3 -W 1 -I eth0 "$DN_IP" > "$EV/negative_control.txt" 2>&1 \
  && echo 'UNEXPECTED: the data network is reachable without 5G' | tee -a "$EV/negative_control.txt" \
  || echo 'ok: the data network is unreachable without the 5G tunnel'
stop_capture
tshark -r "$EV/5g-lab.pcap" -Y 'ngap || pfcp' > "$EV/signaling.txt" 2> "$EV/tshark.txt" || true
bash "$S/analyze_pcap.sh" "$EV/5g-lab.pcap" "$EV/protocols.tsv" || true
python3 "$S/analyze_kpis.py" --ping "$EV/ping.csv" --out "$EV/ping_summary.json"
grep -q ',received' "$EV/ping.csv" || die 'E03: no reply through the tunnel'

log 'E04: TCP throughput'
UE_PID="$(docker inspect -f '{{.State.Pid}}' nr_ue)"
for d in uplink downlink; do
  R=(); [[ $d == uplink ]] || R=(-R)
  "${SUDO[@]}" nsenter -t "$UE_PID" -n timeout 60 iperf3 -c "$DN_IP" -B "$UE_IP" -t 20 -J "${R[@]}" > "$EV/iperf3_$d.json" || echo "iperf3 $d failed"
  sleep 2
done

log "E05: $RESTARTS UPF restarts under a continuous ping"
INTERVAL=0.2 bash "$S/benchmark.sh" "$DN_IP" $((50 + RESTARTS * 75)) "$EV/recovery.csv" uesimtun0 nr_ue & P=$!
sleep 8
for ((i = 1; i <= RESTARTS; i++)); do
  date -u +%s.%N >> "$EV/upf_restart_epoch.txt"
  docker restart -t 1 upf >/dev/null; sleep 14
done
wait "$P" || true
if [[ -z "$(tail -n 25 "$EV/recovery.csv" | grep ',received' || true)" ]]; then
  echo 'No automatic recovery: restarting the UE'
  date -u +%s.%N > "$EV/ue_restart_epoch.txt"
  docker compose -f nr-ue.yaml up -d --force-recreate
  wait_for 40 'session after UE restart' logs_have nr_ue 'PDU session\[[0-9]+\] is successful' || true
  docker logs nr_ue > "$EV/ue_after_recovery.txt" 2>&1
  docker exec nr_ue sh -c 'for i in all uesimtun0; do echo 2 > /proc/sys/net/ipv4/conf/$i/rp_filter; done' || true
  bash "$S/benchmark.sh" "$DN_IP" 10 "$EV/ping_after_ue_restart.csv" uesimtun0 nr_ue || true
fi
collect
log 'Report'
python3 "$S/build_report.py" "$EV"
