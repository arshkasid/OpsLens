# App Service instances recycled by health check

## Symptoms
Intermittent 503 responses on Azure App Service. The Activity Log shows instances being replaced, and
the "Health check status" metric dips below 100 percent. Cold starts follow each replacement.

## Diagnosis
1. Read the configured health check path and verify it from outside:
   ```bash
   az webapp config show -g rg-prod -n app-shop --query "healthCheckPath"
   curl -i https://app-shop.azurewebsites.net/healthz
   ```
2. If the endpoint calls the database or another dependency, a downstream blip fails every instance at once and
   the platform removes them from rotation.
3. Check the kudu log stream (`az webapp log tail`) for timeouts just before each restart.
4. Verify the app answers within the probe window (the platform expects a 200 to 299 reply within about 2 minutes of failures to evict an instance).

## Mitigation
- Make `/healthz` a cheap liveness check that does not touch dependencies; expose a separate `/ready` check for deeper tests.
- Keep "Always On" enabled for Basic and higher plans so the worker stays warm.
- Use at least two instances; with only one instance the platform will not remove it, but it also will not heal.
- Temporarily clear the path with `az webapp config set --generic-configurations '{"healthCheckPath": ""}'` to stop the churn while you fix the probe.

## Prevention
Alert when healthy instance count falls below the minimum and review the probe whenever a new dependency is added.
