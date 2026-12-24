using './main.bicep'

// The same values as .env.example. Use your own NAME_SUFFIX and KEY_VAULT_NAME from .env.
param nameSuffix = 'a1b2c3'
param keyVaultName = 'kv-sketchcart-a1b2c3'
param secretName = 'summarizer-api-key'
