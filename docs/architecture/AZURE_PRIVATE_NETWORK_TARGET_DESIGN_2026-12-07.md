# Azure Private Networking Target Design — 2026-12-07

## Status

Design preparation only. No VNet, subnet, private endpoint, DNS zone, NAT Gateway, route table, NSG, or Azure resource was created or modified. The current Bicep build is not evidence that the private network path is deployable.

## Required connectivity graph

- Azure Databricks classic compute plane -> ADLS Gen2 private endpoints (`dfs` and `blob`) for Bronze/Silver/Gold/checkpoints.
- Azure Databricks classic compute plane -> Event Hubs namespace private endpoint for Kafka over TLS (9093).
- Databricks workspace control plane -> compute plane using secure cluster connectivity; required outbound service endpoints must remain available.
- Azure Container Apps -> only the app endpoints and backend services explicitly required by the two Streamlit applications. Analytics Streamlit -> OLAP only; Operations Streamlit -> OLTP only.
- Local Docker/Airflow -> cloud services through an approved outbound route and Entra identity; it does not require inbound access from Azure.
- OLTP and OLAP VNets remain isolated from each other. No peering or shared application credentials.

## Candidate platform VNet layout

Existing Bicep currently declares `10.63.0.0/16` for the platform VNet and `10.63.1.0/23` for Container Apps. The following unused ranges are candidate allocations only and must be checked against all existing VNets, peering, VPN, and on-premises routes before adoption:

| Subnet | Candidate CIDR | Purpose | Required configuration |
|---|---:|---|---|
| `snet-container-apps` | `10.63.1.0/23` | Container Apps environment | Preserve supported Container Apps delegation/infrastructure requirements |
| `snet-dbx-public` | `10.63.4.0/24` | Databricks VNet injection public subnet (no public node IPs) | Delegate to `Microsoft.Databricks/workspaces`; dedicated NSG |
| `snet-dbx-private` | `10.63.5.0/24` | Databricks VNet injection private subnet | Delegate to `Microsoft.Databricks/workspaces`; dedicated NSG |
| `snet-private-endpoints` | `10.63.8.0/24` | Storage/Event Hubs private endpoints | Private endpoint network policies configured explicitly |

Databricks subnet sizes and network security rules must be checked against the current VNet injection requirements and the expected maximum worker count. Do not assume these /24 allocations are final capacity sizing.

## Private endpoints and DNS

Required private endpoint targets:

1. ADLS Gen2 Blob endpoint (`blob`) and DFS endpoint (`dfs`). Both are required for complete hierarchical namespace behavior and client compatibility.
2. Event Hubs namespace endpoint (`namespace` subresource).
3. Databricks workspace front-end/browser-auth private connectivity only if the selected workspace access model requires it; this is separate from VNet injection for classic compute.

Candidate private DNS zones:

- `privatelink.blob.core.windows.net`
- `privatelink.dfs.core.windows.net`
- `privatelink.servicebus.windows.net`
- Databricks private-link DNS zones only after selecting the supported front-end/private-access design for the workspace region and deployment mode.

Each zone must be linked to the VNet(s) that need resolution. Validate DNS resolution from Databricks compute and Container Apps before disabling public access. Do not create zones with guessed records; use private DNS zone groups on the private endpoints.

## Outbound connectivity

New Azure VNets created after March 31, 2026 do not receive default outbound internet access. A VNet-injected Databricks workspace therefore needs an explicit supported egress design for required control-plane, package, artifact, and approved external API endpoints. Options include NAT Gateway with explicit NSG/UDR controls or Azure Firewall with curated FQDN/network rules. The choice requires a cost review and an allow-list of actual dependencies. Do not create a VNet-injected workspace without resolving this dependency.

## Security controls

- Databricks VNet injection: separate public/private delegated subnets, secure cluster connectivity, no public IPs on cluster nodes, dedicated NSGs, and only documented required rules.
- Storage and Event Hubs: public network access disabled only after private endpoints and DNS are operational and tested.
- Storage shared-key access: remain disabled; use the Access Connector-backed Unity Catalog storage credential.
- Event Hubs: use Access Connector-backed Unity Catalog service credential and Azure Event Hubs Data Receiver for Databricks consumers. Producers receive Data Sender separately, only when a real producer identity is deployed.
- Avoid broad VNet peering. Preserve independent OLTP and OLAP network boundaries.
- Do not use `allowPublicNetworkAccess=false` as a substitute for private endpoint deployment; it blocks connectivity if no private path exists.

## Implementation sequence

1. Read-only inventory all subscription VNets, address spaces, peerings, DNS zones, route tables, NAT gateways, firewalls, private endpoints, and effective NSG rules. Resolve overlap with `10.63.0.0/16` before allocating subnets.
2. Confirm Databricks workspace region, classic compute requirement, Unity Catalog metastore, supported VNet injection API properties, and private-link access model.
3. Approve egress design and estimate NAT Gateway/Firewall and private endpoint costs.
4. Implement VNet/subnets/NSGs/route tables and required outbound path in Bicep; validate with `az bicep build` and deployment what-if.
5. Deploy private endpoints and DNS zones/groups for ADLS and Event Hubs; validate name resolution and TCP connectivity from a controlled test workload.
6. Deploy Databricks workspace with VNet injection and secure cluster connectivity; verify cluster start/termination and access to private endpoints.
7. Create Unity Catalog storage credential and Event Hubs service credential referencing the Access Connector; grant `ACCESS` to the least-privilege job principal.
8. Only after successful tests, disable public network access on the relevant services and verify that public access is rejected while private access succeeds.

## Readiness gate

Current status: **NOT READY FOR PRIVATE CLOUD DEPLOYMENT**. Access Connector and RBAC are now defined in Bicep, but network connectivity, Unity Catalog objects, artifact delivery, and workload-specific identity configuration remain open. Gate 0 remains open and `SCHEMA_FREEZE_GO=NO`.
