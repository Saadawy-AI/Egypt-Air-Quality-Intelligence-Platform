targetScope = 'subscription'

@description('Azure deployment region. UAE North is the selected target; validate service availability before deployment.')
param location string = 'uaenorth'

@description('Short globally unique suffix used in resource names and resource group names.')
@minLength(4)
@maxLength(10)
param nameSuffix string

@description('Deploy ADLS Gen2 storage into the platform resource group. Disabled by default to prevent accidental spend.')
param deployStorage bool = false

@description('Deploy a Kafka-compatible Event Hubs Premium or Dedicated namespace and event hubs into the platform resource group. Disabled by default to prevent accidental spend.')
param deployEventHubs bool = false

@description('Deploy Log Analytics workspace into the platform resource group. Disabled by default.')
param deployMonitoring bool = false

@description('Deploy Azure Databricks workspace (Spark transformations and ML training). Disabled by default to prevent accidental spend.')
param deployDatabricks bool = false

@description('Deploy Azure Container Registry and a Container Apps environment for the Streamlit dashboard. Disabled by default to prevent accidental spend.')
param deployContainerApps bool = false

@description('Azure Databricks SKU. Trial expires; Premium is required for Unity Catalog/access connectors.')
@allowed(['trial', 'standard', 'premium'])
param databricksSku string = 'premium'

@description('Event Hubs namespace SKU. Kafka protocol is supported by Standard, Premium, and Dedicated; Basic does not support Kafka. Premium remains the default for this template.')
@allowed(['Standard', 'Premium', 'Dedicated'])
param eventHubsKafkaSku string = 'Premium'

@description('Explicitly allow public endpoints on platform resources. Keep false for secure deployments; enable only for isolated development experiments.')
param allowPublicNetworkAccess bool = false

@description('Deploy one isolated PostgreSQL Flexible Server for operational OLTP only. The analytical DWH is Databricks + Delta Lake, not PostgreSQL. Disabled by default to prevent accidental spend.')
param deployPostgres bool = false

@description('Administrator login for the OLTP server only.')
param pgOltpAdminLogin string = 'eaqi_oltp_admin'

@description('Administrator password for the OLTP server only. Required when deployPostgres is true; supply it at deployment time and never commit it.')
@secure()
param pgOltpAdminPassword string = ''

@description('PostgreSQL compute SKU. Standard_B1ms is the lowest-cost burstable option.')
param pgSkuName string = 'Standard_B1ms'

@description('PostgreSQL compute tier; must match pgSkuName.')
@allowed(['Burstable', 'GeneralPurpose', 'MemoryOptimized'])
param pgSkuTier string = 'Burstable'

@description('PostgreSQL storage size in GB.')
@minValue(32)
@maxValue(16384)
param pgStorageSizeGB int = 32

@description('PostgreSQL backup retention in days.')
@minValue(7)
@maxValue(35)
param pgBackupRetentionDays int = 7

@description('PostgreSQL high availability mode. Disabled keeps cost minimal.')
@allowed(['Disabled', 'SameZone', 'ZoneRedundant'])
param pgHighAvailability string = 'Disabled'

@description('Resource tags.')
param tags object = {
  project: 'Egypt-Air-Quality-Intelligence-Platform'
  environment: 'non-production'
  managedBy: 'bicep'
  dataClassification: 'telemetry'
}

// The platform data-plane services share the platform resource group. The
// operational PostgreSQL server is isolated in its own resource group below.

var rgPlatformName = 'rg-eaqi-${nameSuffix}-platform'
var rgOltpName = 'rg-eaqi-${nameSuffix}-oltp'
var storageName = take('eaqi${nameSuffix}adls', 24)
var eventHubNamespaceName = take('eaqi-${nameSuffix}-eh', 50)
var workspaceName = take('eaqi-${nameSuffix}-law', 63)
var pgOltpName = take('eaqi-${nameSuffix}-pg-oltp', 63)
var databricksName = take('eaqi-${nameSuffix}-dbx', 30)
var registryName = take('eaqi${nameSuffix}acr', 50)
var containerAppsEnvName = take('eaqi-${nameSuffix}-cae', 32)
var platformVnetName = take('vnet-eaqi-${nameSuffix}', 64)

var deployPlatform = deployStorage || deployEventHubs || deployMonitoring || deployDatabricks || deployContainerApps

resource rgPlatform 'Microsoft.Resources/resourceGroups@2024-03-01' = if (deployPlatform) {
  name: rgPlatformName
  location: location
  tags: tags
}

resource rgOltp 'Microsoft.Resources/resourceGroups@2024-03-01' = if (deployPostgres) {
  name: rgOltpName
  location: location
  tags: union(tags, { dataPlane: 'oltp' })
}

module platform 'modules/platform.bicep' = if (deployPlatform) {
  name: 'platform-${nameSuffix}'
  scope: rgPlatform
  params: {
    location: location
    deployStorage: deployStorage
    deployEventHubs: deployEventHubs
    deployMonitoring: deployMonitoring
    deployDatabricks: deployDatabricks
    deployContainerApps: deployContainerApps
    allowPublicNetworkAccess: allowPublicNetworkAccess
    storageName: storageName
    eventHubNamespaceName: eventHubNamespaceName
    eventHubsKafkaSku: eventHubsKafkaSku
    workspaceName: workspaceName
    databricksName: databricksName
    databricksSku: databricksSku
    registryName: registryName
    containerAppsEnvName: containerAppsEnvName
    platformVnetName: platformVnetName
    tags: tags
  }
}

module pgOltpDeploy 'modules/postgres-isolated.bicep' = if (deployPostgres) {
  name: 'pg-oltp-${nameSuffix}'
  scope: rgOltp
  params: {
    location: location
    serverName: pgOltpName
    databaseName: 'egypt_air_operations'
    adminLogin: pgOltpAdminLogin
    adminPassword: pgOltpAdminPassword
    skuName: pgSkuName
    skuTier: pgSkuTier
    storageSizeGB: pgStorageSizeGB
    backupRetentionDays: pgBackupRetentionDays
    highAvailability: pgHighAvailability
    vnetName: 'vnet-pg-oltp'
    vnetAddressPrefix: '10.61.0.0/16'
    subnetName: 'snet-pg-oltp'
    subnetAddressPrefix: '10.61.1.0/24'
    dnsLinkName: 'eaqi-${nameSuffix}-oltp-link'
    dataPlane: 'oltp'
    purpose: 'operational-transactions'
    tags: tags
    logAnalyticsWorkspaceId: deployMonitoring ? platform!.outputs.logAnalyticsWorkspaceId : ''
  }
}

output platformResourceGroupName string = deployPlatform ? rgPlatformName : ''
output postgresOltpResourceGroupName string = deployPostgres ? rgOltpName : ''
output storageAccountId string = deployStorage ? platform!.outputs.storageAccountId : ''
output eventHubNamespaceId string = deployEventHubs ? platform!.outputs.eventHubNamespaceId : ''
output logAnalyticsWorkspaceId string = deployMonitoring ? platform!.outputs.logAnalyticsWorkspaceId : ''
output databricksWorkspaceId string = deployDatabricks ? platform!.outputs.databricksWorkspaceId : ''
output databricksWorkspaceUrl string = deployDatabricks ? platform!.outputs.databricksWorkspaceUrl : ''
output databricksAccessConnectorId string = deployDatabricks ? platform!.outputs.databricksAccessConnectorId : ''
output databricksAccessConnectorPrincipalId string = deployDatabricks ? platform!.outputs.databricksAccessConnectorPrincipalId : ''
output containerRegistryId string = deployContainerApps ? platform!.outputs.containerRegistryId : ''
output containerRegistryLoginServer string = deployContainerApps ? platform!.outputs.containerRegistryLoginServer : ''
output containerAppsEnvironmentId string = deployContainerApps ? platform!.outputs.containerAppsEnvironmentId : ''
output postgresOltpServerId string = deployPostgres ? pgOltpDeploy!.outputs.serverId : ''
output postgresOltpFqdn string = deployPostgres ? pgOltpDeploy!.outputs.serverFqdn : ''
output postgresOltpPrivateDnsZoneId string = deployPostgres ? pgOltpDeploy!.outputs.privateDnsZoneId : ''
