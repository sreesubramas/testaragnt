# Workload03 - SPX / Service Parts Exchange

**Status:** proposed EU Azure onboarding design only; no resources provisioned or business approval given. Requested 2026-12-04; Kobold After-Sales; business owner Thomas Brandt. Source of truth: [workload.json](workload.json). Rebuild from repository root with `python3 Workload03/build.py` (requires `beautifulsoup4` and Graphviz `dot`).

## Artifacts

- [Filled onboarding sheet](CO+_+Onboarding+sheet.doc) - all general, specification, access, maintenance and backup cells completed or explicitly TBD.
- [Filled technical documentation](CO+_+Technical+documentation.doc) - infrastructure and application answers; SAP-only identifiers and copy/transport fields marked not applicable; requested DEV/QAS/PRD and interfaces filled.
- [Filled communication matrix](CO+_+Communication+matrix.doc) - 13 requested flows, all template default rules preserved.
- [Architecture PNG](architecture.png) and [editable draw.io](architecture.drawio) - same topology generated from the spec.
- [Build script](build.py) - reproducible generation from templates and workload.json.

## Naming and placement

The repository's [naming schema](../templates/schema.naming.json) is authoritative for listed Azure types. **Patterns, not reserved resource names** (org prefix, tenant scope and global uniqueness TBD):

| Resource | Example pattern | Authority |
|---|---|---|
| Resource group | PRD-spx-gwc-rg | schema.naming.json |
| Virtual network | PRD-spx-gwc-vnet | schema.naming.json |
| RHEL VM | prdgwcspxapp01vm | schema.naming.json |
| Storage | prdspxgwcst (global-uniqueness check pending) | schema.naming.json; global availability TBD |
| Key Vault | prd-spx-gwc-kv (global-uniqueness check pending) | schema.naming.json; global availability TBD |
| PostgreSQL Flexible Server | prd-spx-gwc-psql (FALLBACK: flexible-server type absent from naming JSON; owner must approve) | **Fallback, no flexible-server entry in schema** |

DEV, QAS and PRD use distinct infrastructure, identities, data and pipeline approvals. Germany West Central PRD and France Central DR are proposed EU locations, not approved allocations. No production data is to be copied into lower environments without de-identification and approval.

## Design and acceptance

Two or more RHEL 9/Java 17 application VMs across PRD availability zones behind a private internal load balancer; stateless service. Private SPX-operated SFTP ingress VMs behind an internal load balancer, separate from app VMs, with durable EU Blob landing and idempotent import; copy accepted files to a second EU landing store with a confirmed checkpoint; confirm whether dedicated ingress satisfies onto SPX servers. Private Azure Database for PostgreSQL Flexible Server, zone-redundant HA where supported; team approves managed-vs-self-hosted database control boundary. Warm cross-region asynchronous PostgreSQL replica, pre-provisioned private app and SFTP ingress, EU-secondary stock-file landing/replay and WMS failover routing. Confirm secondary copy before acknowledging accepted files or obtain WMS resend/reconciliation contract; monitor DB and file checkpoints, fence old writers, exercise full cutover. <=1h RPO and <=4h RTO remain unproven..

The 99.95% availability, <=1-hour RPO and <=4-hour RTO are **targets to prove**, not guarantees. Synthetic user journeys, zonal/region-failure drills, time-based replication-lag and stock-file copy checkpoints, WMS failover/replay and recoverable monthly backup points for six months must be tested in QAS. Sunday after 22:00 CET/CEST is a proposed change window, not an automatic SLO exclusion. The GA PostgreSQL long-term backup offering is separate from PITR; its weekly backup cadence and policy retention must be checked for a monthly six-month audit point. Current vendor references: https://learn.microsoft.com/en-us/azure/backup/backup-azure-database-postgresql-flex-overview and https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/concepts-read-replicas.

## Decisions / open items

- Business owner: confirm 99.95% SLI measurement/exclusions, Sunday maintenance duration, DR scope and France Central EU location approval.
- Security/privacy: determine data classification, customer address handling with DHL, EU telemetry/backup residency and retention outside database.
- Identity/network: confirm AD SPN/keytab/domain join, WMS/WAN source and destination CIDRs, SFTP file contract and DHL API endpoints/auth.
- WMS and storage owners: agree secondary-region SFTP routing, file resend retention, acceptance acknowledgment only after recoverable secondary copy, failed-copy handling, secondary Blob private networking and file/checkpoint reconciliation.
- DevOps/DBA: decide managed PostgreSQL vs database OS control, provide team UPNs/roles, existing Azure DevOps licensing and subscription/landing-zone details.
- Operations: load-test 400-user model, validate multi-zone availability, DB plus stock-file RPO, timed regional RTO and monthly >=6-month restore evidence.
- Naming: agree org prefix and flexible-server naming entry (absent from JSON); check global namespace availability before Terraform apply.

**No secrets, employee UPNs, service IP addresses or data classification were invented.** Values marked TBD require the named owners' input before Terraform apply.
