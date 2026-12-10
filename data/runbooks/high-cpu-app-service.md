# High CPU on Azure App Service

## Symptoms
Response times rise and the App Service plan CPU percentage stays above 85%.

## Diagnosis
1. Open Application Insights, then Performance, and sort operations by duration.
2. Check whether a recent deployment correlates with the spike (Azure DevOps release history).
3. Run `az monitor metrics list --resource <plan-id> --metric CpuPercentage` for the last hour.

## Mitigation
Scale out the plan by one instance, or swap the staging slot back if the spike began at deploy time.
