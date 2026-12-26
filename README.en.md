# HomeLab: English summary

The full documentation is in French: [README.md](README.md) · [docs/](docs/README.md)

A personal infrastructure: segmented network, encrypted hypervisor, secrets vault and internal PKI, monitoring, intrusion detection, and backups tested by restoring them. Everything is written as Ansible code and can be rebuilt from the repository.

<p align="center">
  <img src="assets/architecture.svg" alt="Architecture: OPNsense firewall, 802.1Q switch, Proxmox server split into trust zones, admin workstation, external copies, planned off-site server" width="100%">
</p>

The homelab has existed since January 2025. The current version, V2, was rebuilt from scratch in October 2026; in ten weeks it has reached 48 Ansible roles and a little over 170 commits. Several hundred flow tests check the firewall rules.

## Main technical choices

- No firewall rule is typed into a GUI. A YAML flow matrix generates both the rules and the tests: allowed flows must pass, everything else must be blocked. The tests run from one probe per VLAN, each in its own network namespace. A [demo](demo/flow-matrix/) shows the mechanism with fictitious data.
- Recovery secrets do not depend on the infrastructure they are meant to rebuild. The vault key is split with Shamir (2 of 3 shares, kept in three places), the root CA is offline, and every FIDO2 key has a twin. The recovery procedures have been rehearsed.
- Agents push their data; monitoring opens no connection to the admin network. An external dead man's switch alerts if monitoring goes silent (tested by stopping Alertmanager).
- Proxmox Backup Server with client-side encryption, a multi-generation off-site copy and an automated restore test. Third-party devices back up to an append-only restic server, so a compromised client cannot delete anything; this was tested.
- Internal traffic is encrypted too: NFSv4 with `sec=krb5p` and a dedicated KDC, TLS from an internal CA for every web UI, and hardware keys for administration.
- The 16 main design decisions are recorded with the rejected alternatives, and the accepted trade-offs are written down.

## Areas covered

| Area | Tools |
| --- | --- |
| Network security | OPNsense, 802.1Q VLANs, WireGuard, Unbound, Suricata |
| Systems and virtualization | Proxmox VE, ZFS native encryption, Debian built with debootstrap, unprivileged LXC with a shared GPU |
| Infrastructure as Code | Ansible (48 idempotent roles, custom filter and plugins), pytest, libvirt test bench |
| Secrets and identity | OpenBao (KV, PKI, AppRole, Shamir), MIT Kerberos, FIDO2 (`ed25519-sk`, WebAuthn) |
| Storage and backup | NFSv4 krb5p, mergerfs on btrfs, Proxmox Backup Server, append-only restic |
| Observability and detection | Grafana Alloy, Prometheus, Loki, Alertmanager, Grafana, ntfy, Wazuh |

## Status

Network, hypervisor, backups, storage, monitoring and media services are in service and validated. Client workstations are being set up, pending test hardware. The end-to-end acceptance test comes next. Planned: an always-on off-site backup server that will also host video surveillance.

## About this repository

This public repository is written separately from the private one. It contains the design documentation and a demo; the infrastructure code stays private. Addresses, hostnames, accounts, paths and configuration values have been removed, and machines are referred to by their role. A script checks for leftover sensitive information before each publication.

## License

Documentation and diagrams are licensed under [CC BY 4.0](LICENSE-docs); the demo code is licensed under [MIT](demo/flow-matrix/LICENSE). © 2026 Spartan-John-117.

The software mentioned (Proxmox, OPNsense, Wazuh, etc.) remains under its own licenses, and its names and logos belong to their respective owners.
