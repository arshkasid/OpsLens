param location string = resourceGroup().location
param planName string = 'asp-api-prod'

resource plan 'Microsoft.Web/serverfarms@2023-01-01' = {
  name: planName
  location: location
  sku: {
    name: 'P1v3'
  }
}

resource api 'Microsoft.Web/sites@2023-01-01' = {
  name: 'app-api-prod'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    siteConfig: {
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
    }
  }
}
