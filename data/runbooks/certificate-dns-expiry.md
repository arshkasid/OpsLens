# TLS certificate and DNS expiry

## Symptoms
Browsers show "Your connection is not private" or NET::ERR_CERT_DATE_INVALID. API clients fail with
`certificate has expired`. A domain may also stop resolving after its registration lapses.

## Diagnosis
1. Check the served certificate and its end date:
   ```bash
   echo | openssl s_client -connect shop.example.com:443 -servername shop.example.com 2>/dev/null | openssl x509 -noout -dates -issuer
   ```
2. Check which certificate the Azure resource is bound to. For Front Door or Application Gateway look at the listener's certificate secret ID in Key Vault.
3. Confirm DNS: `dig +short shop.example.com` and `dig NS example.com`. A missing answer with SERVFAIL points to a lapsed zone delegation.
4. For App Service managed certificates, verify the CNAME and the `asuid` TXT record still exist; renewal silently fails when they are removed.

## Mitigation
Renew or import a new certificate in Key Vault, then rebind:
```bash
az keyvault certificate create --vault-name kv-prod-core --name shop-cert --policy @cert-policy.json
az webapp config ssl bind -g rg-prod -n app-shop --certificate-thumbprint <thumbprint> --ssl-type SNI
```
If the domain registration expired, renew with the registrar first; propagation can take up to 48 hours depending on TTL.

## Prevention
Alert 30, 14 and 7 days before expiry using a Key Vault certificate near-expiry event and a synthetic availability test
that checks the certificate end date.
