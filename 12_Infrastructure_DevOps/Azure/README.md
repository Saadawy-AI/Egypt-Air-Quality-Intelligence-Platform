# Azure Infrastructure

This directory contains the initial Azure Infrastructure as Code foundation. It is a compatibility-spike starting point, not a production deployment package. Deployment flags remain disabled by default.

## Active architecture direction

- Azure Event Hubs with Kafka endpoint for event transport (Standard, Premium, or Dedicated; validate quota, compatibility, throughput, retention, and cost).
- ADLS Gen2 with hierarchical namespace for Bronze, Silver, Gold and checkpoints.
- Azure Databricks Serverless for Spark processing.
- PySpark DataFrame API for DWH transformations.
- Delta Lake on ADLS Gen2 for analytical storage.
- Unity Catalog for table metadata, discovery and governance.
- Azure Database for PostgreSQL Flexible Server for operational OLTP only.
- Airflow metadata remains in its own PostgreSQL service in the local runtime; a separate cloud metadata deployment is a later decision.
- Entra workload identities, least-privilege RBAC, private networking/private DNS and Azure Monitor.
- Key Vault only for secrets that cannot be replaced by managed identity.

There is no PostgreSQL OLAP server, database, or deployment module. The former PostgreSQL OLAP design was superseded on 2026-12-08.

The architecture decision and trade-offs are documented in docs/architecture/DWH_IMPLEMENTATION_DECISION_2026-12-08.md and docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md.

## Operational PostgreSQL (OLTP)

When deployPostgres is enabled, the template creates one isolated PostgreSQL Flexible Server for egypt_air_operations in its own resource group, VNet, delegated subnet, private DNS zone, and administrator credential pair.

| Concern | OLTP |
|---|---|
| Resource group | rg-eaqi-<suffix>-oltp |
| Server name | eaqi-<suffix>-pg-oltp |
| Database | egypt_air_operations |
| VNet | vnet-pg-oltp (10.61.0.0/16) |
| Delegated subnet | snet-pg-oltp (10.61.1.0/24) |
| Private DNS zone | Own privatelink.postgres.database.azure.com zone linked only to vnet-pg-oltp |
| Admin parameters | pgOltpAdminLogin / pgOltpAdminPassword |
| Purpose tag | operational-transactions |

- No public endpoint is enabled; the server is reachable only through its private DNS zone and VNet.
- Runtime application roles are created for OLTP workloads only. No analytical facts, dimensions, rankings, or Gold loaders belong in this database.
- The administrator password is a secure deployment input; never write it to a parameters file or commit it.
- Defaults are cost-safe: Standard_B1ms, 32 GB, 7-day backup retention, HA disabled. Change only after a cost review.
- Diagnostics are sent to the platform Log Analytics workspace only when deployMonitoring is enabled.
- Entra authentication is enabled, but an Entra administrator is not assigned yet; that belongs to the identity/security gate.

Because the template creates a resource group, deploy it at subscription scope:

    az deployment sub create --location uaenorth
      --template-file 12_Infrastructure_DevOps/Azure/main.bicep
      --parameters 12_Infrastructure_DevOps/Azure/main.parameters.example.json
      --parameters deployPostgres=true
                   pgOltpAdminPassword='<oltp-password>'

## Files

| File | Purpose |
|---|---|
| main.bicep | Subscription-scope entry point: creates resource groups and calls modules |
| modules/platform.bicep | Optional ADLS Gen2, Kafka-capable Event Hubs, Databricks, ACR and Container Apps environment |
| modules/postgres-isolated.bicep | One isolated PostgreSQL Flexible Server for operational OLTP |
| databricks/jobs/*.json | Databricks Jobs API definitions, where maintained locally |
| main.parameters.example.json | Non-secret parameter example; deployment flags are disabled |
| ../../.github/workflows/ci.yml | CI validation and Bicep compilation |

## Deployment switches

| Parameter | Default | Provisions |
|---|---|---|
| deployStorage | false | ADLS Gen2 with HNS and bronze/silver/gold/checkpoints filesystems |
| deployEventHubs | false | Kafka-capable Event Hubs namespace (Standard/Premium/Dedicated) and four declared topics |
| deployPostgres | false | One isolated PostgreSQL Flexible Server for OLTP only |
| deployDatabricks | false | Databricks workspace for Serverless Spark and Unity Catalog |
| deployContainerApps | false | ACR, VNet and Container Apps environment for Streamlit |
| deployMonitoring | false | Log Analytics workspace |

The Event Hubs Kafka endpoint is supported on Standard, Premium, and Dedicated tiers; Basic does not support Kafka. The template defaults to Premium. The live EAQI namespace inspected on 2026-12-10 uses Standard with Kafka-capable event hubs; keep the template default separate from the existing deployment and cost-review any future change.

## Historical preparation-state notes (2026-11-25)

- Azure CLI login succeeded for the enabled default subscription.
- Selected region: UAE North.
- Subscription role assignment query returned Owner.
- Microsoft.Storage, Microsoft.EventHub and Microsoft.DBforPostgreSQL resource providers are registered.
- GitHub Actions CI previously passed Python regression, Compose validation and Bicep compilation.
- The owner reported $190 promotional credit, authorized up to $185 of usage, and requested an alert when remaining credit reaches $20. Credit expiry and billing details have not yet been independently verified.
- Azure Budgets query returned an empty list; no budget was visible through that query.
- No paid Azure resources have been deployed from this repository's Bicep. A storage account, egypthairqualitylake, exists from earlier manual cloud work and is used as the lake; it has HNS enabled.

## Databricks managed identity and data-plane RBAC

When deployDatabricks=true, the platform module defines a system-assigned Azure Databricks Access Connector. When storage and/or Event Hubs are also enabled, the connector receives:

- Storage Blob Data Contributor scoped separately to each bronze, silver, gold, and checkpoints filesystem.
- Azure Event Hubs Data Receiver scoped to the Event Hubs namespace. No Event Hubs sender role is granted to the Databricks identity.

The main deployment exposes the Access Connector resource ID and managed-identity principal ID as outputs. These outputs are inputs for the later Unity Catalog service credential and storage credential setup. Bicep does not create Unity Catalog objects because those are workspace/metastore-level objects and require an attached Unity Catalog metastore plus an authorized account-level operator.

This is IaC preparation only. It does not assign roles in the live subscription until an explicitly approved deployment is run. Role assignment propagation can take several minutes. The Databricks VNet injection/private connectivity design is still incomplete; do not disable public network access until the private path is implemented and verified.

## Template limitations

The current Bicep foundation is incomplete. It does not yet provision the complete production topology, including:

- Private endpoints and private DNS for Storage and Event Hubs.
- PostgreSQL Entra administrators, managed identities and scoped role assignments for workloads.
- Key Vault policies/RBAC and secret rotation controls.
- Unity Catalog metastore/service-credential objects and job compute policies (the Access Connector Azure resource and its data-plane RBAC are defined, but Databricks-side credential objects still require workspace/metastore setup).
- Container Apps apps (the environment and registry are defined; the Streamlit apps must be built and deployed by CI/CD).
- Tested disaster recovery, fault injection, replay and end-to-end cloud lineage.

The template defaults to Event Hubs Premium and disables public network access by default. However, private endpoints, DNS, Databricks VNet injection, and controlled outbound connectivity are not yet implemented. With public access disabled and no private path, workloads will not be able to connect. Successful Bicep compilation does not imply production readiness.

## Deployment guardrails

1. Do not run az deployment, create resources or enable paid services without explicit owner approval after reviewing the deployment plan.
2. Verify credit type, remaining balance, expiry and billing scope in Cost Management + Billing.
3. Configure budget notifications and validate recipients. Budgets notify; they do not automatically stop resources.
4. The requested $20 remaining-credit warning and $185 maximum authorized usage are operational guardrails, not a hard Azure spending cap. Define a shutdown procedure separately and account for billing/credit reporting delay.
5. Confirm regional service availability, quotas, SKU constraints and a written cost estimate in UAE North.
6. Add private networking, identity and diagnostics before any workload is exposed.
7. Run Bicep build and deployment what-if with reviewed parameters before deployment.
8. Preserve environment isolation and use unique cloud storage/checkpoint paths; never reuse local Docker volumes as cloud state.
9. Never commit subscription identifiers, tenant identifiers, credentials, SAS tokens, connection strings or private keys.

## Validation

From the repository root:

    az bicep build --file 12_Infrastructure_DevOps/Azure/main.bicep --stdout > /dev/null

A successful compile checks template syntax only. It does not validate quota, policy, service availability, cost, permissions for every resource, runtime compatibility or production security.

## Readiness decision

Current status remains NOT READY FOR AZURE DEPLOYMENT. Continue with read-only account, billing, quota and service-availability checks, then close the architecture/security/IaC gaps before considering a non-production deployment. See docs/reports/AZURE_READINESS_REVIEW_2026-11-25.md.

## Read-only deployed-resource review — 2026-12-10

The following configuration was inspected from the currently selected Azure subscription without changing any resource:

| Area | Observed result |
|---|---|
| Databricks | One Premium workspace in UAE North; ARM provisioning state Succeeded; current ARM property `isUcEnabled=true` |
| ADLS Gen2 | StorageV2, HNS enabled, Standard_LRS, TLS 1.2, blob public access disabled; public network access enabled |
| Lake filesystems | bronze, silver, gold, checkpoints, research |
| Event Hubs | Standard namespace, Active; air-quality, openaq-measurements, weather are Active, each with 4 partitions and 1-day retention |
| Key Vault | Standard; soft-delete and purge-protection enabled; public network access enabled; RBAC authorization disabled (access-policy model) |

A fresh authenticated Databricks Workspace API read on 2026-12-10 confirmed an attached metastore, default catalog eaqi_databricks_workspace, two schemas, 16 tables, one managed cams_staging volume, five external locations and two storage credentials. A new Azure ARM read on 2026-12-11 returned isUcEnabled=true, resolving the earlier inconsistent false value. Unity Catalog is active in the workspace. The workspace identity is not an account admin, so account-level metastores list remains unavailable even though metastores current succeeds. See docs/reports/EAQI_DATABRICKS_LIVE_AUDIT_2026-12-10.md.

The portal warning about a reduced default compute size remains unresolved: a valid region quota reading was not obtained. Azure resource provisioning success does not establish workspace quota, compute startup, identity, catalog attachment, or job readiness.

### Observed drift between the live resources and local Bicep

- The live ADLS account has an additional research filesystem. The current Bicep filesystem array declares bronze, silver, gold, and checkpoints only.
- The Bicep module declares four Event Hubs, including silver-batch-notifications, with 3 partitions and 7-day retention. The live namespace inspected here has three Event Hubs, each with 4 partitions and 1-day retention.
- The local Bicep allowPublicNetworkAccess default is false, while the inspected Storage, Event Hubs, and Key Vault resources reported public network access enabled.
- The template defaults Event Hubs to Premium, while the live namespace uses Standard.

These differences are documented as configuration drift, not as instructions to overwrite the live resources. Do not deploy the template merely to reconcile these values; first decide which runtime configuration is authoritative and validate workload impact.

This review did not start compute, launch Jobs, run SQL, deploy Bicep, change networking, change Key Vault access, or alter storage/Event Hubs resources. az bicep build passed locally; this is a template syntax check only.
