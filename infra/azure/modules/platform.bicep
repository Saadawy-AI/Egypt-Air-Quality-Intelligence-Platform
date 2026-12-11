param location string

param deployStorage bool
param deployEventHubs bool
param deployMonitoring bool
param deployDatabricks bool
param deployContainerApps bool
param allowPublicNetworkAccess bool

param storageName string
param eventHubNamespaceName string
@allowed(['Standard', 'Premium', 'Dedicated'])
param eventHubsKafkaSku string = 'Premium'
param workspaceName string
param databricksName string
@allowed(['trial', 'standard', 'premium'])
param databricksSku string = 'premium'
param registryName string
param containerAppsEnvName string
param platformVnetName string

param tags object

// Kafka topics used by the platform. Event Hubs Kafka clients address an event
// hub by its topic name, so every Kafka topic needs a matching event hub.
var kafkaTopics = [
  'air-quality'
  'weather'
  'openaq-measurements'
  'silver-batch-notifications'
]

// ---- Data Lake Storage Gen2 ------------------------------------------------

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = if (deployStorage) {
  name: storageName
  location: location
  tags: tags
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    isHnsEnabled: true
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    publicNetworkAccess: allowPublicNetworkAccess ? 'Enabled' : 'Disabled'
    networkAcls: {
      bypass: allowPublicNetworkAccess ? 'AzureServices' : 'None'
      defaultAction: allowPublicNetworkAccess ? 'Allow' : 'Deny'
    }
  }
}

// Bronze, Silver and Gold are business datasets. Checkpoints are a separate
// filesystem so Spark streaming state never shares a lifecycle with them.
var storageFilesystems = [
  'bronze'
  'silver'
  'gold'
  'checkpoints'
]

resource filesystems 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [
  for name in storageFilesystems: if (deployStorage) {
    parent: storageProperties
    name: name
    properties: { publicAccess: 'None' }
  }
]

resource storageProperties 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = if (deployStorage) {
  parent: storage
  name: 'default'
}

// ---- Event Hubs (Kafka surface) -------------------------------------------

// Event Hubs supports the Kafka protocol on Standard, Premium, and Dedicated
// tiers (Basic is unsupported). Premium remains the default, but Standard is
// valid when its throughput, partitions, retention, and quota meet workload needs.
resource eventHubNamespace 'Microsoft.EventHub/namespaces@2024-01-01' = if (deployEventHubs) {
  name: eventHubNamespaceName
  location: location
  tags: tags
  sku: {
    name: eventHubsKafkaSku
    tier: eventHubsKafkaSku
    capacity: 1
  }
  properties: {
    isAutoInflateEnabled: false
    maximumThroughputUnits: 0
    publicNetworkAccess: allowPublicNetworkAccess ? 'Enabled' : 'Disabled'
    kafkaEnabled: true
  }
}

resource eventHubs 'Microsoft.EventHub/namespaces/eventhubs@2024-01-01' = [
  for topic in kafkaTopics: if (deployEventHubs) {
    parent: eventHubNamespace
    name: topic
    properties: {
      messageRetentionInDays: 7
      partitionCount: 3
      status: 'Active'
    }
  }
]

// ---- Azure Databricks -----------------------------------------------------

resource databricks 'Microsoft.Databricks/workspaces@2024-05-01' = if (deployDatabricks) {
  name: databricksName
  location: location
  tags: union(tags, { workload: 'spark-and-ml' })
  sku: { name: databricksSku }
  properties: {
    managedResourceGroupId: subscriptionResourceId(
      'Microsoft.Resources/resourceGroups',
      'rg-eaqi-dbx-${databricksName}-managed'
    )
    publicNetworkAccess: allowPublicNetworkAccess ? 'Enabled' : 'Disabled'
  }
}

// ---- Databricks managed identity and least-privilege data access -----------

// Unity Catalog uses this Access Connector identity for service credentials
// (Event Hubs) and storage credentials (ADLS Gen2). It is separate from the
// Databricks workspace resource identity.
resource databricksAccessConnector 'Microsoft.Databricks/accessConnectors@2024-05-01' = if (deployDatabricks) {
  name: '${databricksName}-ac'
  location: location
  tags: union(tags, { workload: 'databricks-unity-catalog-identity' })
  identity: {
    type: 'SystemAssigned'
  }
}

var storageBlobDataContributorRoleId = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
)
var eventHubsDataReceiverRoleId = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  'a638d3c7-ab3a-418d-83e6-5f17a39d4fde'
)

// Scope data-plane permissions to each filesystem, not the whole account.
resource databricksLakeFilesystemAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for (filesystemName, i) in storageFilesystems: if (deployDatabricks && deployStorage) {
    name: guid(filesystems[i].id, databricksAccessConnector!.id, storageBlobDataContributorRoleId)
    scope: filesystems[i]
    properties: {
      roleDefinitionId: storageBlobDataContributorRoleId
      principalId: databricksAccessConnector!.identity.principalId
      principalType: 'ServicePrincipal'
    }
  }
]

// Spark consumes Event Hubs; no sender permission is granted to this identity.
resource databricksEventHubsReceiverAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployDatabricks && deployEventHubs) {
  name: guid(eventHubNamespace.id, databricksAccessConnector!.id, eventHubsDataReceiverRoleId)
  scope: eventHubNamespace
  properties: {
    roleDefinitionId: eventHubsDataReceiverRoleId
    principalId: databricksAccessConnector!.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// ---- Azure Container Registry + Container Apps ----------------------------

resource registry 'Microsoft.ContainerRegistry/registries@2023-11-01-preview' = if (deployContainerApps) {
  name: registryName
  location: location
  tags: tags
  sku: { name: 'Basic' }
  properties: {
    adminUserEnabled: false
    publicNetworkAccess: allowPublicNetworkAccess ? 'Enabled' : 'Disabled'
    policies: { retentionPolicy: { status: 'enabled', days: 30 } }
  }
}

resource platformVnet 'Microsoft.Network/virtualNetworks@2024-05-01' = if (deployContainerApps) {
  name: platformVnetName
  location: location
  tags: tags
  properties: { addressSpace: { addressPrefixes: ['10.63.0.0/16'] } }
}

resource containerAppsSubnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = if (deployContainerApps) {
  parent: platformVnet
  name: 'snet-container-apps'
  properties: { addressPrefix: '10.63.1.0/23' }
}

resource containerAppsEnv 'Microsoft.App/managedEnvironments@2024-03-01' = if (deployContainerApps) {
  name: containerAppsEnvName
  location: location
  tags: tags
  properties: {
    vnetConfiguration: { infrastructureSubnetId: containerAppsSubnet.id }
  }
}

// ---- Log Analytics --------------------------------------------------------

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = if (deployMonitoring) {
  name: workspaceName
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    publicNetworkAccessForIngestion: allowPublicNetworkAccess ? 'Enabled' : 'Disabled'
    publicNetworkAccessForQuery: allowPublicNetworkAccess ? 'Enabled' : 'Disabled'
  }
}

output storageAccountId string = deployStorage ? storage.id : ''
output storageDfsEndpoint string = deployStorage ? storage!.properties.primaryEndpoints.dfs : ''
output eventHubNamespaceId string = deployEventHubs ? eventHubNamespace.id : ''
output eventHubKafkaEndpoint string = deployEventHubs ? '${eventHubNamespaceName}.servicebus.windows.net:9093' : ''
output logAnalyticsWorkspaceId string = deployMonitoring ? workspace.id : ''
output databricksWorkspaceId string = deployDatabricks ? databricks.id : ''
output databricksWorkspaceUrl string = deployDatabricks ? databricks!.properties.workspaceUrl : ''
output containerRegistryId string = deployContainerApps ? registry!.id : ''
output containerRegistryLoginServer string = deployContainerApps ? registry!.properties.loginServer : ''
output containerAppsEnvironmentId string = deployContainerApps ? containerAppsEnv!.id : ''

output databricksAccessConnectorId string = deployDatabricks ? databricksAccessConnector!.id : ''
output databricksAccessConnectorPrincipalId string = deployDatabricks ? databricksAccessConnector!.identity.principalId : ''
