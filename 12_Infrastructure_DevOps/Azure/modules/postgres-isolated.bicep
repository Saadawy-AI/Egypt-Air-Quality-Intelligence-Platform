// Deploys exactly one PostgreSQL Flexible Server with its own VNet, delegated
// subnet, private DNS zone and database. The module is instantiated once per
// data plane into a dedicated resource group, so OLTP and OLAP share nothing.

param location string

param serverName string
param databaseName string
param adminLogin string
@secure()
param adminPassword string

param skuName string
param skuTier string
param storageSizeGB int
param backupRetentionDays int
@allowed(['Disabled', 'SameZone', 'ZoneRedundant'])
param highAvailability string

param vnetName string
param vnetAddressPrefix string
param subnetName string
param subnetAddressPrefix string
param dnsLinkName string

@description('Data plane label used in tags, for example oltp or olap.')
param dataPlane string
@description('Short purpose description used in tags.')
param purpose string

param tags object

@description('Optional Log Analytics workspace resource ID for diagnostics. Empty disables diagnostics.')
param logAnalyticsWorkspaceId string = ''

var dnsZoneName = 'privatelink.postgres.database.azure.com'

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: vnetName
  location: location
  tags: union(tags, { dataPlane: dataPlane })
  properties: {
    addressSpace: { addressPrefixes: [vnetAddressPrefix] }
  }
}

resource subnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  parent: vnet
  name: subnetName
  properties: {
    addressPrefix: subnetAddressPrefix
    delegations: [
      {
        name: 'postgres-flexible-server'
        properties: { serviceName: 'Microsoft.DBforPostgreSQL/flexibleServers' }
      }
    ]
  }
}

resource dnsZone 'Microsoft.Network/privateDnsZones@2024-06-01' = {
  name: dnsZoneName
  location: 'global'
  tags: union(tags, { dataPlane: dataPlane })
}

resource dnsLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: dnsZone
  name: dnsLinkName
  location: 'global'
  properties: {
    registrationEnabled: false
    virtualNetwork: { id: vnet.id }
  }
}

resource server 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: serverName
  location: location
  tags: union(tags, { dataPlane: dataPlane, purpose: purpose })
  sku: { name: skuName, tier: skuTier }
  properties: {
    version: '16'
    administratorLogin: adminLogin
    administratorLoginPassword: adminPassword
    authConfig: {
      activeDirectoryAuth: 'Enabled'
      passwordAuth: 'Enabled'
      tenantId: tenant().tenantId
    }
    storage: {
      storageSizeGB: storageSizeGB
      autoGrow: 'Enabled'
    }
    backup: {
      backupRetentionDays: backupRetentionDays
      geoRedundantBackup: 'Disabled'
    }
    highAvailability: { mode: highAvailability }
    network: {
      delegatedSubnetResourceId: subnet.id
      privateDnsZoneArmResourceId: dnsZone.id
    }
  }
  dependsOn: [dnsLink]
}

resource database 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: server
  name: databaseName
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (logAnalyticsWorkspaceId != '') {
  name: 'eaqi-pg-${dataPlane}'
  scope: server
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [{ categoryGroup: 'allLogs', enabled: true }]
    metrics: [{ category: 'AllMetrics', enabled: true }]
  }
}

output serverId string = server.id
output serverFqdn string = server.properties.fullyQualifiedDomainName
output databaseName string = database.name
output privateDnsZoneId string = dnsZone.id
output vnetId string = vnet.id
