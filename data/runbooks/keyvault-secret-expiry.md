# Key Vault secret and certificate expiry

## Symptoms
Applications start returning 401 or 403 from a downstream API, pipelines fail with "service principal secret expired",
or a Key Vault `SecretNearExpiry` Event Grid event arrives in the platform channel.

## Diagnosis
1. List secrets that expire in the next 30 days:
   ```bash
   az keyvault secret list --vault-name kv-prod-core \
     --query "[?attributes.expires!=null && attributes.expires<'2026-02-01'].{name:name,expires:attributes.expires}" -o table
   ```
2. Do the same for certificates with `az keyvault certificate list`.
3. Find which workloads consume the secret: search the Key Vault diagnostic logs in Log Analytics:
   ```kusto
   AzureDiagnostics
   | where ResourceType == "VAULTS" and OperationName == "SecretGet"
   | summarize count() by CallerIPAddress, requestUri_s
   ```
4. Check whether the app caches the value. Many apps read a secret only at start-up and need a restart.

## Mitigation
Create a new secret version, then restart or redeploy consumers:
```bash
az keyvault secret set --vault-name kv-prod-core --name payments-api-key --value "$NEW_VALUE" --expires 2027-01-31T00:00:00Z
az webapp restart -g rg-prod -n app-payments
```
For service principal credentials, run `az ad app credential reset --id <appId> --append` and update the Azure DevOps
service connection afterwards. App Service Key Vault references pick up new versions on their own within roughly a day,
unless you pinned a version in the reference URI.

## Prevention
Enable the near-expiry Event Grid subscription, use certificate auto-rotation policies, and prefer managed identities over secrets.
