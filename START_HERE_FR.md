# Guide de démarrage — français

**Projet :** Cloud-Native 5G Core Network — Telecom Engineering Lab.

Ce dépôt déploie un réseau 5G SA **simulé** (Open5GS + UERANSIM), puis mesure l'inscription du terminal, la session PDU, la latence, le débit et la reprise après panne. Le logiciel 5G vient de projets tiers ; ce dépôt apporte l'automatisation, les expériences et l'analyse.

## État

- **Fait :** expériences E01 à E05 exécutées sur GitHub Actions, avec preuves brutes dans `evidence/`.
- **À venir :** déploiement Kubernetes, plusieurs terminaux simultanés.

Les résultats et leurs limites sont dans le `README.md` et dans `docs/EXPERIMENTS.md`.

## Relancer le labo

**Sur GitHub :** pousser une modification de `scripts/` sur une branche `lab/...`. Les preuves sont ajoutées à la branche.

**Sur Ubuntu 24.04 :** installer Docker, `tshark`, `tcpdump` et `iperf3`, puis :

```bash
bash scripts/preflight.sh
bash scripts/bootstrap.sh
bash scripts/run_lab.sh
```

## Comprendre une exécution

1. `ue-cycles/ue-1.txt` : l'inscription et la session, vues du terminal.
2. `signaling.txt` : les messages échangés entre le gNB, l'AMF, le SMF et l'UPF.
3. `5g-lab.pcap` : la capture à ouvrir dans Wireshark.
4. `SUMMARY.md` : le tableau des mesures.
