# Azure Network Read-only Inventory — 2026-12-07

## Scope and safety

Read-only Azure CLI inventory of the active subscription. No resource, network setting, firewall rule, DNS record, role assignment, or data was changed. No deployment or what-if operation was run.

## Subscription inventory

- Subscription context: enabled.
- Resource groups visible: `egypt-air` and the Synapse-managed resource group.
- Network resource inventory returned no resources of type Virtual Networks, Private Endpoints, Private DNS Zones, Route Tables, NAT Gateways, Network Security Groups, or Azure Firewalls.
- `az network vnet list` returned an empty list.
- Private Endpoint inventory returned an empty list.
- Event Hubs namespaces: none.
- Azure Databricks workspaces: none.

The resource inventory currently contains the existing ADLS Gen2 account and an existing Azure Synapse workspace with its SQL and Spark pools. Synapse's managedVirtualNetwork property is null, its public network access is enabled, and it has no workspace private endpoint connections. No Synapse managed private endpoints were returned.

## Existing ADLS Gen2 network posture

Storage account: `egypthairqualitylake` in `egypt-air`.

- `publicNetworkAccess`: `Enabled`.
- `networkAcls.defaultAction`: `Allow`.
- `networkAcls.bypass`: `AzureServices`.
- IP allowlist: empty.
- VNet rules: empty.
- Private endpoint connections: empty.
- `allowSharedKeyAccess`: `true`.

This confirms that the current lake account is publicly reachable at the storage network boundary and still permits Shared Key authentication. It does not meet the approved target security posture. Do not change these settings until the private connectivity path and Entra/Unity Catalog identity have been deployed and tested.

## Address-space assessment

No Azure VNet resources were found in the active subscription. Therefore the current subscription inventory shows no existing VNet CIDR overlap with the candidate project ranges:

- OLTP candidate: `10.61.0.0/16`.
- OLAP candidate: `10.62.0.0/16`.
- Platform candidate: `10.63.0.0/16`.

The current Bicep defines the platform VNet only when `deployContainerApps=true`, with `snet-container-apps` at `10.63.1.0/23`. It does not yet define Databricks delegated subnets or a private-endpoint subnet. The proposed Databricks ranges in the private-network design are unallocated candidates, not approved CIDRs.

Absence of VNets in this subscription is not proof that these ranges do not overlap with a corporate VPN, on-premises network, another subscription, peered tenant network, or external connectivity domain. Those ranges must be confirmed by the owner/network administrator before final allocation.

## Security and deployment implications

1. Do not set Storage `publicNetworkAccess=Disabled` yet: there is no private endpoint or private DNS path, so clients would lose access.
2. Do not disable Shared Key until the Access Connector, Unity Catalog storage credential, and all required workload identities have been configured and validated.
3. Do not deploy Databricks VNet injection until the dedicated public/private delegated subnets, NSGs, secure cluster connectivity, DNS, and outbound egress design are implemented.
4. The existing Synapse workspace is outside the approved target data-plane design. Do not repurpose it as the Azure Databricks workspace or infer it provides private connectivity.
5. The current Bicep VNet is conditional on Container Apps only. Databricks deployment must either provision its own isolated VNet or explicitly extend a platform VNet with correctly delegated Databricks subnets and private endpoints. This is an architectural decision, not yet implemented.
6. The independent OLTP and OLAP VNets remain separate; do not add peering between them.

## Result

**Inventory completed; private network is not ready for deployment.** There is no current Azure VNet/Private Endpoint/DNS infrastructure to reuse. The next implementation task is to settle whether Databricks and Container Apps share a platform VNet or use separate VNets, then encode the exact supported Databricks subnet/NSG/egress requirements in Bicep. No Azure changes were made.
