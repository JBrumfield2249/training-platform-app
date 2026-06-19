param appName string = 'brooklyn-training-platform'
param location string = resourceGroup().location
param skuName string = 'B1'
param pythonVersion string = 'PYTHON|3.11'
resource plan 'Microsoft.Web/serverfarms@2023-12-01' = { name: '${appName}-plan' location: location sku: { name: skuName tier: 'Basic' } kind: 'linux' properties: { reserved: true } }
resource site 'Microsoft.Web/sites@2023-12-01' = { name: appName location: location kind: 'app,linux' properties: { serverFarmId: plan.id httpsOnly: true siteConfig: { linuxFxVersion: pythonVersion appSettings: [ { name: 'SCM_DO_BUILD_DURING_DEPLOYMENT', value: 'true' } { name: 'PORT', value: '8000' } { name: 'SECRET_KEY', value: 'REPLACE_ME' } ] } } }
