# High CPU on Azure App Service

## Symptoms
Response times rise and the App Service plan CPU percentage stays above 85%.

## Diagnosis
1. Open Application Insights, then Performance, and sort operations by duration.
2. Check whether a recent deployment correlates with the spike (Azure DevOps release history).
3. Run `az monitor metrics list --resource <plan-id> --metric CpuPercentage` for the last hour.

## Mitigation
Scale out the plan by one instance, or swap the staging slot back if the spike began at deploy time.

Afterwards, profile the hot path: enable the Application Insights Profiler or capture a Kudu process dump
and look for regex backtracking, synchronous calls in loops, or an unbounded cache refresh.

## Rollback
Run `az webapp deployment slot swap -g rg-prod -n app-shop --slot staging --target-slot production` to restore the previous build.
