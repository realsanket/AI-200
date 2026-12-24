// The function app from the lab "Configure and deploy a function app", written as Bicep so a pipeline can create it.
// It makes the app on the Flex Consumption plan with its own identity, gives that identity the right to read secrets
// from the vault setup.sh made, and then adds the application setting that points at the secret. The order is the one
// in the lab: app, identity, vault access, setting. The code is deployed afterwards, by the pipeline.

@description('A few lowercase letters and digits that make the names unique, for example the NAME_SUFFIX in .env.')
@minLength(3)
@maxLength(8)
param nameSuffix string

@description('The region. It must support Flex Consumption.')
param location string = resourceGroup().location

@description('The Key Vault that setup.sh made, in the same resource group.')
param keyVaultName string

@description('The secret in that vault.')
param secretName string = 'summarizer-api-key'

var storageAccountName = 'stsketchcart${nameSuffix}'
var functionAppName = 'func-sketchcart-docs-${nameSuffix}'
var planName = 'plan-sketchcart-docs-${nameSuffix}'
var storageIdentityName = 'id-sketchcart-docs-${nameSuffix}'
var deploymentContainerName = 'app-package'

// Built-in role definition IDs.
var storageBlobDataOwner = 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
var storageQueueDataContributor = '974c5e8b-45b9-4653-ba55-5f855dd0fb88'
var storageTableDataContributor = '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
var keyVaultSecretsUser = '4633458b-17de-408a-b874-0445c86b69e6'

// The storage account every function app needs. No shared keys: the app signs in with an identity.
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
  }

  resource blobService 'blobServices' = {
    name: 'default'

    // Flex Consumption keeps the deployed code package in this container.
    resource deploymentContainer 'containers' = {
      name: deploymentContainerName
    }
  }
}

// The app reaches its storage account with this user-assigned identity, as in Microsoft's Flex Consumption sample.
// It exists before the app does, so its roles are in place first.
resource storageIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: storageIdentityName
  location: location
}

resource blobOwnerRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, storageIdentity.id, storageBlobDataOwner)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataOwner)
    principalId: storageIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource queueContributorRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, storageIdentity.id, storageQueueDataContributor)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageQueueDataContributor)
    principalId: storageIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource tableContributorRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, storageIdentity.id, storageTableDataContributor)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageTableDataContributor)
    principalId: storageIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: planName
  location: location
  kind: 'functionapp'
  sku: {
    tier: 'FlexConsumption'
    name: 'FC1'
  }
  properties: {
    reserved: true // Linux
  }
}

// The app has a system-assigned identity of its own, which the Key Vault reference uses (it lives and dies with the
// app), and the user-assigned identity above for its storage account.
resource functionApp 'Microsoft.Web/sites@2024-04-01' = {
  name: functionAppName
  location: location
  kind: 'functionapp,linux'
  identity: {
    type: 'SystemAssigned, UserAssigned'
    userAssignedIdentities: {
      '${storageIdentity.id}': {}
    }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}${deploymentContainerName}'
          authentication: {
            type: 'UserAssignedIdentity'
            userAssignedIdentityResourceId: storageIdentity.id
          }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: 40
        instanceMemoryMB: 2048
      }
      runtime: {
        name: 'python'
        version: '3.13'
      }
    }
  }
  dependsOn: [
    blobOwnerRole
    queueContributorRole
    tableContributorRole
  ]
}

// Vault access for the app's system-assigned identity: it can read secrets, nothing else. The vault uses Azure RBAC.
resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource secretsUserRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault.id, functionApp.id, keyVaultSecretsUser)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUser)
    principalId: functionApp.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// The settings come last, after the vault access exists: the Key Vault reference is the secret's value for the code.
resource appSettings 'Microsoft.Web/sites/config@2024-04-01' = {
  parent: functionApp
  name: 'appsettings'
  properties: {
    AzureWebJobsStorage__accountName: storage.name
    AzureWebJobsStorage__credential: 'managedidentity'
    AzureWebJobsStorage__clientId: storageIdentity.properties.clientId
    SUMMARIZER_API_KEY: '@Microsoft.KeyVault(VaultName=${keyVaultName};SecretName=${secretName})'
  }
  dependsOn: [
    secretsUserRole
  ]
}

output functionAppName string = functionApp.name
output functionAppHostName string = functionApp.properties.defaultHostName
